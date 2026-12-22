// FTMIBridge: a pass-through Audio Unit (aufx) whose only job is to live inside the host
// process and expose that process's runtime over a local socket (see bridge_server.m).
// It does not touch the audio passing through it and changes nothing in the host.
//
// Plug-in ABI: the SDK's own AudioComponentPlugInInterface — Open, Close and a Lookup that
// returns the function implementing a selector (NULL = not implemented). Each function's
// arguments are those of the matching public API call, as spelled out by the SDK's
// AudioUnit*Proc typedefs.

#import <AudioToolbox/AudioToolbox.h>
#import "bridge_server.h"

#define kBridgeType         'aufx'
#define kBridgeSubtype      'FtBr'
#define kBridgeManufacturer 'Ftmi'
#define kBridgeVersion      0x00020000
#define kParamCount         1
#define kMaxNotify          4
#define kMaxListeners       16
#define kDefaultMaxFrames   512
#define kMaxFramesLimit     16384	// input scratch is allocated once per instance for this many frames

#ifndef kComponentVersionSelect
#define kComponentVersionSelect (-4)	// legacy Component Manager selector, still asked of plug-ins
#endif

typedef struct {
	AudioUnitPropertyID property;
	AudioUnitPropertyListenerProc proc;
	void *userData;
} BridgeListener;

// One instance per AudioUnit; the interface stays first so the host can call through it.
typedef struct {
	AudioComponentPlugInInterface iface;
	AudioComponentInstance instance;
	Boolean initialized;
	AudioStreamBasicDescription inFormat;
	AudioStreamBasicDescription outFormat;
	Boolean outputFormatSet;
	Boolean inputFormatSet;
	AURenderCallbackStruct input;	// the upstream render callback the host installs on the input bus
	Boolean hasInput;
	AudioUnitConnection connection;	// or the upstream unit the host connects, pull-model style
	Boolean hasConnection;
	Float32 *inputStorage;	// kMaxFramesLimit frames per channel: where the upstream renders
	UInt32 maxFrames;
	UInt32 bypass;
	AUPreset preset;	// the name is owned by the unit once a host hands it over
	AudioTimeStamp playTime;
	AudioUnitParameterValue params[kParamCount];
	AURenderCallbackStruct notify[kMaxNotify];
	UInt32 notifyCount;
	BridgeListener listeners[kMaxListeners];
	UInt32 listenerCount;
} BridgeAU;

static AudioStreamBasicDescription DefaultFormat(void) {
	AudioStreamBasicDescription format = {
		.mSampleRate = 44100,
		.mFormatID = kAudioFormatLinearPCM,
		.mFormatFlags = kAudioFormatFlagsNativeFloatPacked | kAudioFormatFlagIsNonInterleaved,
		.mChannelsPerFrame = 2,
		.mBytesPerPacket = sizeof(Float32),
		.mFramesPerPacket = 1,
		.mBytesPerFrame = sizeof(Float32),
		.mBitsPerChannel = 8 * sizeof(Float32),
	};
	return format;
}

// One input bus, one output bus, one global element; parameter properties address a parameter by element.
static OSStatus CheckElement(AudioUnitPropertyID property, AudioUnitScope scope, AudioUnitElement element) {
	if (property == kAudioUnitProperty_ParameterInfo || property == kAudioUnitProperty_ParameterStringFromValue)
		return (scope == kAudioUnitScope_Global && element < kParamCount) ? noErr : kAudioUnitErr_InvalidParameter;
	if (property == kAudioUnitProperty_ParameterList || property == kAudioUnitProperty_ClassInfo)
		if (scope != kAudioUnitScope_Global) return kAudioUnitErr_InvalidScope;
	if (element != 0) return kAudioUnitErr_InvalidElement;
	if (scope == kAudioUnitScope_Global || scope == kAudioUnitScope_Input || scope == kAudioUnitScope_Output) return noErr;
	return kAudioUnitErr_InvalidScope;
}

// ClassInfo is a CFDictionary that the host releases. Its keys are CoreAudio's, lower-case.
static CFDictionaryRef ClassInfoDictionary(void) {
	return (__bridge_retained CFDictionaryRef)@{
		@"type": [NSNumber numberWithInt:(int)kBridgeType],			// numberWithInt: boxing the
		@"subtype": [NSNumber numberWithInt:(int)kBridgeSubtype],		// 'aufx' literal directly
		@"manufacturer": [NSNumber numberWithInt:(int)kBridgeManufacturer],	// keeps only its last char
		@"version": [NSNumber numberWithInt:(int)kBridgeVersion],
		@"name": @"FTMIBridge",
	};
}

static Boolean SupportedChannels(UInt32 channels) {
	return channels == 1 || channels == 2;	// mono and stereo, the pairs SupportedNumChannels publishes
}

// The pass-through copies channel for channel, so in and out must be the same shape.
static Boolean CompatibleSides(BridgeAU *au) {
	if (!au->inputFormatSet) return true;
	return au->inFormat.mChannelsPerFrame == au->outFormat.mChannelsPerFrame
		&& (au->inFormat.mFormatFlags & kAudioFormatFlagIsNonInterleaved) == (au->outFormat.mFormatFlags & kAudioFormatFlagIsNonInterleaved);
}

// auval insists on hearing about every property change from inside SetProperty.
static void NotifyChanged(BridgeAU *au, AudioUnitPropertyID property, AudioUnitScope scope, AudioUnitElement element) {
	for (UInt32 i = 0; i < au->listenerCount; i++) {
		BridgeListener l = au->listeners[i];
		if (l.property == property && l.proc) l.proc(l.userData, (AudioUnit)(void *)au, property, scope, element);
	}
}

static OSStatus BridgeGetPropertyInfo(void *self, AudioUnitPropertyID property, AudioUnitScope scope, AudioUnitElement element, UInt32 *outDataSize, Boolean *outWritable) {
	(void)self;
	OSStatus err = CheckElement(property, scope, element);
	if (err) return err;
	UInt32 size = 0;
	Boolean writable = false;
	switch (property) {
		case kAudioUnitProperty_ClassInfo:
			size = sizeof(CFDictionaryRef);
			break;
		case kAudioUnitProperty_ElementCount:
			size = sizeof(UInt32);
			break;
		case kAudioUnitProperty_StreamFormat:
			if (scope == kAudioUnitScope_Global) return kAudioUnitErr_InvalidScope;
			size = sizeof(AudioStreamBasicDescription);
			writable = true;
			break;
		case kAudioUnitProperty_MaximumFramesPerSlice:
			size = sizeof(UInt32);
			writable = true;
			break;
		case kAudioUnitProperty_SampleRate:
			size = sizeof(Float64);
			writable = true;
			break;
		case kAudioUnitProperty_SetRenderCallback:
		case kAudioUnitProperty_MakeConnection:
			if (scope != kAudioUnitScope_Input) return kAudioUnitErr_InvalidScope;
			size = (property == kAudioUnitProperty_SetRenderCallback) ? sizeof(AURenderCallbackStruct) : sizeof(AudioUnitConnection);
			writable = true;
			break;
		case kAudioUnitProperty_BypassEffect:
		case kAudioUnitProperty_PresentPreset:
			if (scope != kAudioUnitScope_Global) return kAudioUnitErr_InvalidScope;
			size = (property == kAudioUnitProperty_BypassEffect) ? sizeof(UInt32) : sizeof(AUPreset);
			writable = true;
			break;
		case kAudioUnitProperty_SupportedNumChannels:
			size = 2 * sizeof(AUChannelInfo);
			break;
		case kAudioUnitProperty_ParameterList:
			size = kParamCount * sizeof(AudioUnitParameterID);
			break;
		case kAudioUnitProperty_ParameterInfo:
			size = sizeof(AudioUnitParameterInfo);
			break;
		case kAudioUnitProperty_ParameterStringFromValue:
			size = sizeof(AudioUnitParameterStringFromValue);
			break;
		case kAudioUnitProperty_Latency:
		case kAudioUnitProperty_TailTime:
			if (scope != kAudioUnitScope_Global) return kAudioUnitErr_InvalidScope;
			size = sizeof(Float64);
			break;
		case kAudioUnitProperty_PresentationLatency:
			size = sizeof(Float64);
			break;
		case kAudioUnitProperty_CurrentPlayTime:
			size = sizeof(AudioTimeStamp);
			writable = true;
			break;
		case kAudioUnitProperty_ContextName:
			size = sizeof(CFStringRef);
			writable = true;
			break;
		default:
			return kAudioUnitErr_InvalidProperty;
	}
	if (outDataSize) *outDataSize = size;
	if (outWritable) *outWritable = writable;
	return noErr;
}

static void FillParameterInfo(AudioUnitParameterInfo *info) {
	memset(info, 0, sizeof *info);
	info->flags = kAudioUnitParameterFlag_IsReadable | kAudioUnitParameterFlag_IsWritable | kAudioUnitParameterFlag_HasName | kAudioUnitParameterFlag_HasCFNameString | kAudioUnitParameterFlag_CFNameRelease;
	info->cfNameString = CFSTR("Bridge Gate");
	strlcpy(info->name, "Gate", sizeof info->name);
	info->unit = kAudioUnitParameterUnit_Boolean;
	info->minValue = 0;
	info->maxValue = 1;
	info->defaultValue = 1;
}

static OSStatus BridgeGetProperty(void *self, AudioUnitPropertyID property, AudioUnitScope scope, AudioUnitElement element, void *outData, UInt32 *ioDataSize) {
	BridgeAU *au = self;
	UInt32 size = 0;
	OSStatus err = BridgeGetPropertyInfo(self, property, scope, element, &size, NULL);
	if (err) return err;
	if (ioDataSize) *ioDataSize = size;
	if (!outData) return noErr;	// size query only
	switch (property) {
		case kAudioUnitProperty_ClassInfo:
			*(CFDictionaryRef *)outData = ClassInfoDictionary();
			break;
		case kAudioUnitProperty_ElementCount:
			*(UInt32 *)outData = 1;
			break;
		case kAudioUnitProperty_StreamFormat:
			*(AudioStreamBasicDescription *)outData = (scope == kAudioUnitScope_Input) ? au->inFormat : au->outFormat;
			break;
		case kAudioUnitProperty_MaximumFramesPerSlice:
			*(UInt32 *)outData = au->maxFrames;
			break;
		case kAudioUnitProperty_SampleRate:
		case kAudioUnitProperty_Latency:
		case kAudioUnitProperty_TailTime:
		case kAudioUnitProperty_PresentationLatency:
			*(Float64 *)outData = (property == kAudioUnitProperty_SampleRate) ? au->outFormat.mSampleRate : 0;
			break;
		case kAudioUnitProperty_SetRenderCallback:
			*(AURenderCallbackStruct *)outData = au->input;
			break;
		case kAudioUnitProperty_BypassEffect:
			*(UInt32 *)outData = au->bypass;
			break;
		case kAudioUnitProperty_PresentPreset:
			*(AUPreset *)outData = au->preset;	// the one setting there is
			break;
		case kAudioUnitProperty_SupportedNumChannels: {
			AUChannelInfo info[2] = { { 1, 1 }, { 2, 2 } };
			memcpy(outData, info, sizeof info);
			break;
		}
		case kAudioUnitProperty_ParameterList:
			for (UInt32 i = 0; i < kParamCount; i++) ((AudioUnitParameterID *)outData)[i] = i;
			break;
		case kAudioUnitProperty_ParameterInfo:
			FillParameterInfo(outData);
			break;
		case kAudioUnitProperty_ParameterStringFromValue: {
			AudioUnitParameterStringFromValue *query = outData;
			Boolean on = query->inValue ? (*query->inValue >= 0.5) : (au->params[query->inParamID] >= 0.5);
			query->outString = CFStringCreateWithCString(NULL, on ? "On" : "Off", kCFStringEncodingUTF8);	// the caller releases it
			break;
		}
		case kAudioUnitProperty_CurrentPlayTime:
			*(AudioTimeStamp *)outData = au->playTime;
			break;
		case kAudioUnitProperty_ContextName:
			*(CFStringRef *)outData = CFSTR("");
			break;
	}
	if (ioDataSize) *ioDataSize = size;
	return noErr;
}

static OSStatus BridgeSetProperty(void *self, AudioUnitPropertyID property, AudioUnitScope scope, AudioUnitElement element, const void *inData, UInt32 inDataSize) {
	BridgeAU *au = self;
	UInt32 size = 0;
	Boolean writable = false;
	OSStatus err = BridgeGetPropertyInfo(self, property, scope, element, &size, &writable);
	if (err) return err;
	if (!writable) return kAudioUnitErr_PropertyNotWritable;
	if (inDataSize < size) return kAudioUnitErr_InvalidPropertyValue;
	switch (property) {
		case kAudioUnitProperty_StreamFormat: {
			AudioStreamBasicDescription format = *(const AudioStreamBasicDescription *)inData;
			if (format.mFormatID != kAudioFormatLinearPCM || !SupportedChannels(format.mChannelsPerFrame)) return kAudioUnitErr_FormatNotSupported;
			// Each side is set on its own; whether the two fit together is decided at Initialize.
			if (scope == kAudioUnitScope_Input) {
				au->inFormat = format;
				au->inputFormatSet = true;
			} else {
				au->outFormat = format;
				au->outputFormatSet = true;
			}
			NotifyChanged(au, property, scope, 0);
			break;
		}
		case kAudioUnitProperty_MaximumFramesPerSlice:
			if (*(const UInt32 *)inData > kMaxFramesLimit) return kAudioUnitErr_InvalidPropertyValue;
			au->maxFrames = *(const UInt32 *)inData;
			NotifyChanged(au, property, kAudioUnitScope_Global, 0);
			break;
		case kAudioUnitProperty_SampleRate:
			au->outFormat.mSampleRate = au->inFormat.mSampleRate = *(const Float64 *)inData;
			NotifyChanged(au, property, kAudioUnitScope_Global, 0);
			break;
		case kAudioUnitProperty_SetRenderCallback:
			au->input = *(const AURenderCallbackStruct *)inData;
			au->hasInput = (au->input.inputProc != NULL);
			break;
		case kAudioUnitProperty_MakeConnection:	// a NULL source disconnects
			au->connection = *(const AudioUnitConnection *)inData;
			au->hasConnection = (au->connection.sourceAudioUnit != NULL);
			break;
		case kAudioUnitProperty_BypassEffect:
			au->bypass = *(const UInt32 *)inData ? 1 : 0;
			NotifyChanged(au, property, kAudioUnitScope_Global, 0);
			break;
		case kAudioUnitProperty_PresentPreset: {	// the unit keeps its own reference to the name, whatever the caller does with its own
			AUPreset preset = *(const AUPreset *)inData;
			if (preset.presetNumber < -1) return kAudioUnitErr_InvalidPropertyValue;
			if (au->preset.presetName) CFRelease(au->preset.presetName);
			au->preset = (AUPreset){ preset.presetNumber, preset.presetName ? (CFStringRef)CFRetain(preset.presetName) : CFSTR("Untitled") };
			break;
		}
		case kAudioUnitProperty_CurrentPlayTime:
			au->playTime = *(const AudioTimeStamp *)inData;
			break;
		case kAudioUnitProperty_ContextName:
			break;
	}
	return noErr;
}

// Accepted and remembered, never fired: the bridge changes no property on its own.
static OSStatus BridgeAddPropertyListener(void *self, AudioUnitPropertyID property, AudioUnitPropertyListenerProc proc, void *userData) {
	BridgeAU *au = self;
	if (proc && au->listenerCount < kMaxListeners) au->listeners[au->listenerCount++] = (BridgeListener){ property, proc, userData };
	return noErr;
}

static void DropListener(BridgeAU *au, AudioUnitPropertyID property, AudioUnitPropertyListenerProc proc, void *userData, Boolean byUserData) {
	UInt32 kept = 0;
	for (UInt32 i = 0; i < au->listenerCount; i++) {
		BridgeListener l = au->listeners[i];
		Boolean same = l.property == property && l.proc == proc && (!byUserData || l.userData == userData);
		if (same) continue;
		au->listeners[kept++] = l;
	}
	au->listenerCount = kept;
}

static OSStatus BridgeRemovePropertyListener(void *self, AudioUnitPropertyID property, AudioUnitPropertyListenerProc proc) {
	DropListener(self, property, proc, NULL, false);
	return noErr;
}

static OSStatus BridgeRemovePropertyListenerWithUserData(void *self, AudioUnitPropertyID property, AudioUnitPropertyListenerProc proc, void *userData) {
	DropListener(self, property, proc, userData, true);
	return noErr;
}

static OSStatus BridgeAddRenderNotify(void *self, AURenderCallback proc, void *userData) {
	BridgeAU *au = self;
	if (!proc) return kAudioUnitErr_InvalidParameter;
	if (au->notifyCount == kMaxNotify) return kAudioUnitErr_InvalidParameterValue;
	au->notify[au->notifyCount++] = (AURenderCallbackStruct){ proc, userData };
	return noErr;
}

static OSStatus BridgeRemoveRenderNotify(void *self, AURenderCallback proc, void *userData) {
	BridgeAU *au = self;
	UInt32 kept = 0;
	for (UInt32 i = 0; i < au->notifyCount; i++) {
		AURenderCallbackStruct n = au->notify[i];
		if (n.inputProc == proc && n.inputProcRefCon == userData) continue;
		au->notify[kept++] = n;
	}
	au->notifyCount = kept;
	return noErr;
}

static OSStatus BridgeGetParameter(void *self, AudioUnitParameterID parameter, AudioUnitScope scope, AudioUnitElement element, AudioUnitParameterValue *outValue) {
	BridgeAU *au = self;
	if (scope != kAudioUnitScope_Global || element != 0 || parameter >= kParamCount) return kAudioUnitErr_InvalidParameter;
	*outValue = au->params[parameter];
	return noErr;
}

static OSStatus BridgeSetParameter(void *self, AudioUnitParameterID parameter, AudioUnitScope scope, AudioUnitElement element, AudioUnitParameterValue value, UInt32 bufferOffset) {
	BridgeAU *au = self;
	(void)bufferOffset;
	if (scope != kAudioUnitScope_Global || element != 0 || parameter >= kParamCount) return kAudioUnitErr_InvalidParameter;
	au->params[parameter] = value < 0 ? 0 : (value > 1 ? 1 : value);
	return noErr;
}

static OSStatus BridgeScheduleParameters(void *self, const AudioUnitParameterEvent *events, UInt32 count) {
	for (UInt32 i = 0; i < count; i++)	// nothing to ramp: immediate events land at once, ramps are ignored
		if (events[i].scope == kAudioUnitScope_Global && events[i].eventType == kParameterEvent_Immediate)
			BridgeSetParameter(self, events[i].parameter, kAudioUnitScope_Global, events[i].element, events[i].eventValues.immediate.value, 0);
	return noErr;
}

static OSStatus BridgeRender(void *self, AudioUnitRenderActionFlags *ioActionFlags, const AudioTimeStamp *timeStamp, UInt32 bus, UInt32 frames, AudioBufferList *data) {
	BridgeAU *au = self;
	if (bus != 0) return kAudioUnitErr_InvalidParameter;
	if (!au->initialized) return kAudioUnitErr_Uninitialized;
	if (frames == 0) return noErr;
	if (!timeStamp || !data) return kAudioUnitErr_InvalidParameter;
	if (frames > au->maxFrames || frames > kMaxFramesLimit) return kAudioUnitErr_TooManyFramesToProcess;
	// Validators probe with empty and odd-sized buffers: a buffer may be absent (NULL data), but a
	// present one must be large enough.
	UInt32 bytesPerFrame = au->outFormat.mBytesPerFrame;
	Boolean interleaved = (au->outFormat.mFormatFlags & kAudioFormatFlagIsNonInterleaved) == 0;
	UInt32 buffers = interleaved ? 1 : au->outFormat.mChannelsPerFrame;
	if (buffers == 0 || buffers > 2 || data->mNumberBuffers != buffers) return kAudioUnitErr_InvalidParameter;
	for (UInt32 i = 0; i < buffers; i++)
		if (data->mBuffers[i].mData && data->mBuffers[i].mDataByteSize < frames * bytesPerFrame) return kAudioUnitErr_InvalidPropertyValue;

	if (ioActionFlags) *ioActionFlags &= ~kAudioUnitRenderAction_OutputIsSilence;
	for (UInt32 i = 0; i < au->notifyCount; i++) {
		AudioUnitRenderActionFlags flags = kAudioUnitRenderAction_PreRender;
		au->notify[i].inputProc(au->notify[i].inputProcRefCon, &flags, timeStamp, bus, frames, data);
	}
	OSStatus err = noErr;
	Boolean silent = true;
	if ((au->hasConnection || au->hasInput) && CompatibleSides(au)) {
		// The upstream renders into our own input scratch, in the layout it was told; never into the host's buffers.
		struct { AudioBufferList list; AudioBuffer second; } input;
		UInt32 bytes = frames * bytesPerFrame;
		input.list.mNumberBuffers = buffers;
		input.list.mBuffers[0] = (AudioBuffer){ interleaved ? au->inFormat.mChannelsPerFrame : 1, bytes, au->inputStorage };
		if (buffers == 2) input.list.mBuffers[1] = (AudioBuffer){ 1, bytes, au->inputStorage + kMaxFramesLimit };
		AudioUnitRenderActionFlags flags = 0;
		if (au->hasConnection)
			err = AudioUnitRender(au->connection.sourceAudioUnit, &flags, timeStamp, au->connection.sourceOutputNumber, frames, &input.list);
		else
			err = au->input.inputProc(au->input.inputProcRefCon, &flags, timeStamp, 0, frames, &input.list);
		if (!err) {
			silent = (flags & kAudioUnitRenderAction_OutputIsSilence) != 0;
			for (UInt32 i = 0; i < buffers; i++)
				if (data->mBuffers[i].mData) memcpy(data->mBuffers[i].mData, input.list.mBuffers[i].mData, bytes);
		}
	}
	if (!err && silent) {
		for (UInt32 i = 0; i < buffers; i++)
			if (data->mBuffers[i].mData) memset(data->mBuffers[i].mData, 0, frames * bytesPerFrame);
		if (ioActionFlags) *ioActionFlags |= kAudioUnitRenderAction_OutputIsSilence;
	}
	AudioUnitRenderActionFlags post = kAudioUnitRenderAction_PostRender | (ioActionFlags ? (*ioActionFlags & kAudioUnitRenderAction_OutputIsSilence) : 0);
	for (UInt32 i = 0; i < au->notifyCount; i++)
		au->notify[i].inputProc(au->notify[i].inputProcRefCon, &post, timeStamp, bus, frames, data);
	return err;
}

static OSStatus BridgeInitialize(void *self) {
	BridgeAU *au = self;
	if (!CompatibleSides(au)) return kAudioUnitErr_FormatNotSupported;
	if (au->maxFrames == 0) au->maxFrames = kDefaultMaxFrames;
	au->initialized = true;
	return noErr;
}

static OSStatus BridgeUninitialize(void *self) {
	((BridgeAU *)self)->initialized = false;
	return noErr;
}

static OSStatus BridgeReset(void *self, AudioUnitScope scope, AudioUnitElement element) {
	(void)self; (void)scope; (void)element;
	return noErr;
}

static OSStatus BridgeVersion(void *self) {
	(void)self;
	return kBridgeVersion;
}

static OSStatus BridgeOpen(void *self, AudioComponentInstance instance) {
	BridgeAU *au = self;
	au->instance = instance;
	au->preset = (AUPreset){ 0, CFSTR("Default") };
	au->inputStorage = calloc((size_t)kMaxFramesLimit * 2, sizeof(Float32));
	FTMIBridgeServerNote("Audio Unit opened");
	FTMIBridgeServerStart();
	return au->inputStorage ? noErr : memFullErr;
}

static OSStatus BridgeClose(void *self) {
	BridgeAU *au = self;
	if (au->preset.presetName) CFRelease(au->preset.presetName);
	free(au->inputStorage);
	free(au);
	return noErr;
}

static AudioComponentMethod BridgeLookup(SInt16 selector) {
	switch (selector) {
		case kAudioUnitInitializeSelect:						return (AudioComponentMethod)BridgeInitialize;
		case kAudioUnitUninitializeSelect:					return (AudioComponentMethod)BridgeUninitialize;
		case kAudioUnitGetPropertyInfoSelect:				return (AudioComponentMethod)BridgeGetPropertyInfo;
		case kAudioUnitGetPropertySelect:					return (AudioComponentMethod)BridgeGetProperty;
		case kAudioUnitSetPropertySelect:					return (AudioComponentMethod)BridgeSetProperty;
		case kAudioUnitAddPropertyListenerSelect:			return (AudioComponentMethod)BridgeAddPropertyListener;
		case kAudioUnitRemovePropertyListenerSelect:			return (AudioComponentMethod)BridgeRemovePropertyListener;
		case kAudioUnitRemovePropertyListenerWithUserDataSelect:	return (AudioComponentMethod)BridgeRemovePropertyListenerWithUserData;
		case kAudioUnitAddRenderNotifySelect:				return (AudioComponentMethod)BridgeAddRenderNotify;
		case kAudioUnitRemoveRenderNotifySelect:				return (AudioComponentMethod)BridgeRemoveRenderNotify;
		case kAudioUnitGetParameterSelect:					return (AudioComponentMethod)BridgeGetParameter;
		case kAudioUnitSetParameterSelect:					return (AudioComponentMethod)BridgeSetParameter;
		case kAudioUnitScheduleParametersSelect:				return (AudioComponentMethod)BridgeScheduleParameters;
		case kAudioUnitRenderSelect:						return (AudioComponentMethod)BridgeRender;
		case kAudioUnitResetSelect:						return (AudioComponentMethod)BridgeReset;
		case kComponentVersionSelect:						return (AudioComponentMethod)BridgeVersion;
		default:										return NULL;	// no MIDI, no offline Process: this is a plain effect
	}
}

__attribute__((visibility("default")))
AudioComponentPlugInInterface *FTMIBridgeFactory(const AudioComponentDescription *inDescription) {
	(void)inDescription;
	BridgeAU *au = calloc(1, sizeof *au);
	if (!au) return NULL;
	au->iface = (AudioComponentPlugInInterface){ BridgeOpen, BridgeClose, BridgeLookup, NULL };
	au->inFormat = au->outFormat = DefaultFormat();
	au->maxFrames = kDefaultMaxFrames;
	au->params[0] = 1;
	return &au->iface;
}
