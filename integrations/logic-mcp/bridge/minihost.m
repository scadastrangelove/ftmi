// minihost: exercises the AU the way a mixer host (and auval) does, outside Logic. Every check runs
// the same code path Logic will hit, so a bug shows up here and not in a running project.
//
//   ./minihost                              run the checks against the installed component
//   ./minihost --bundle build/FTMIBridge.component/Contents/MacOS/FTMIBridge [20]
//                                           run them against a built bundle without installing it,
//                                           then stay up 20 s so bridge.py can query the server inside
//   ./minihost --hostile --bundle ... [20]  the same, with stand-ins for Logic's Logic Remote classes,
//                                           shaped like what breaks unguarded probes (see below)
//   ./minihost --hostile --dialogs --bundle ... [40]
//                                           the same, with a stand-in dispatcher whose command 1 asks a question
//                                           in a modal alert — for the probes that answer dialogs (see below)

#import <Foundation/Foundation.h>
#import <AppKit/AppKit.h>
#import <AudioToolbox/AudioToolbox.h>
#import <dlfcn.h>
#import <objc/runtime.h>

#define kFrames 512
#define CHECK(condition, name) do { \
	if (condition) printf("PASS %s\n", name); \
	else { printf("FAIL %s (line %d, err %d)\n", name, __LINE__, (int)err); failures++; } \
} while (0)

static int gNotifyCalls, gListenerCalls;

static OSStatus Upstream(void *refCon, AudioUnitRenderActionFlags *flags, const AudioTimeStamp *timeStamp, UInt32 bus, UInt32 frames, AudioBufferList *data) {
	(void)refCon; (void)flags; (void)timeStamp; (void)bus;
	for (UInt32 b = 0; b < data->mNumberBuffers; b++) {
		Float32 *samples = data->mBuffers[b].mData;
		for (UInt32 i = 0; i < frames; i++) samples[i] = (Float32)i + (b ? 100000 : 0);
	}
	return noErr;
}

static OSStatus Notify(void *refCon, AudioUnitRenderActionFlags *flags, const AudioTimeStamp *timeStamp, UInt32 bus, UInt32 frames, AudioBufferList *data) {
	(void)refCon; (void)flags; (void)timeStamp; (void)bus; (void)frames; (void)data;
	gNotifyCalls++;
	return noErr;
}

static void Listener(void *refCon, AudioUnit unit, AudioUnitPropertyID property, AudioUnitScope scope, AudioUnitElement element) {
	(void)refCon; (void)unit; (void)property; (void)scope; (void)element;
	gListenerCalls++;
}

static AudioStreamBasicDescription Stereo(UInt32 channels) {
	return (AudioStreamBasicDescription){
		.mSampleRate = 48000,
		.mFormatID = kAudioFormatLinearPCM,
		.mFormatFlags = kAudioFormatFlagsNativeFloatPacked | kAudioFormatFlagIsNonInterleaved,
		.mChannelsPerFrame = channels,
		.mBytesPerPacket = sizeof(Float32),
		.mFramesPerPacket = 1,
		.mBytesPerFrame = sizeof(Float32),
		.mBitsPerChannel = 8 * sizeof(Float32),
	};
}

#pragma mark - hostile doubles of Logic's Logic Remote classes (--hostile)

// The gate runs every probe here first. A probe written against Logic's classes finds nothing in a plain
// host and passes for free. With the doubles it meets the shapes that took Logic down on 2026-12-22 00:18:
// a routing table whose first entry is a bare NSValue (MACore's registerObject: boxes the first responder of
// a pattern and only makes an array from the second on), getters that answer numbers, patterns that are not
// arrays, a responder that throws. Nothing here behaves like Logic — only like what can go wrong.

static NSString *gDelivered;	// what the fake responders were last handed

@interface HostileResponder : NSObject
@property (strong) id patterns;		// an array in the kind world; here also a set, a string, nothing
@property (assign) BOOL throws;
@end

@implementation HostileResponder
- (id)addressPatterns { return self.patterns; }
- (BOOL)isActive { return YES; }
- (void)messageReceivedAtAddress:(NSString *)address withArgument:(id)argument fromPeer:(id)peer {
	if (self.throws) [NSException raise:@"HostileResponder" format:@"a responder that throws"];
	gDelivered = [NSString stringWithFormat:@"%@ <- %@ (peer %@)", address, argument, peer ? NSStringFromClass([peer class]) : @"nil"];
}
@end

static HostileResponder *gQuiet, *gThrower, *gSetPatterns, *gStringPatterns;

@interface MAPeerRouter : NSObject
@end

@implementation MAPeerRouter
+ (instancetype)sharedRouter { static MAPeerRouter *router; static dispatch_once_t once; dispatch_once(&once, ^{ router = [MAPeerRouter new]; }); return router; }
- (NSDictionary *)routings {
	gQuiet = [HostileResponder new], gQuiet.patterns = @[@"/"];					// answers everything: the bare NSValue
	gThrower = [HostileResponder new], gThrower.throws = YES, gThrower.patterns = @[@"/throws"];	// raises on delivery
	gSetPatterns = [HostileResponder new], gSetPatterns.patterns = [NSSet setWithObject:@"/x/"];
	gStringPatterns = [HostileResponder new], gStringPatterns.patterns = @"/nothing/";
	return @{ @"/": [NSValue valueWithPointer:(__bridge void *)gQuiet], @"/x/": @[[NSValue valueWithPointer:(__bridge void *)gSetPatterns]], @"/throws/": [NSValue valueWithPointer:(__bridge void *)gThrower] };
}
- (BOOL)isConnected { return YES; }			// a number where a probe that boxed it as an object would read 0x1
- (BOOL)canUseJSON { return YES; }
- (NSInteger)hostType { return 7; }
- (NSArray *)connectedMAPeers { return @[]; }
- (NSArray *)foundPeers { return @[]; }
- (NSArray *)availablePeers { return @[]; }
- (void)routeMessage:(id)message withArgument:(id)argument fromPeer:(id)peer { gDelivered = [NSString stringWithFormat:@"%@ <- %@ (router)", message, argument]; }
@end

@interface MAPeer : NSObject
@end
@implementation MAPeer
+ (instancetype)peerWithPeerID:(id)peerID type:(NSInteger)type andProtocolVersion:(NSInteger)version { return [MAPeer new]; }
@end

@interface MCPeerID : NSObject
@end
@implementation MCPeerID
- (instancetype)initWithDisplayName:(NSString *)name { return [super init]; }
@end

@interface LgLogicRemoteController : NSObject
@end
@implementation LgLogicRemoteController
+ (instancetype)sharedControllerIfConnected { return [LgLogicRemoteController new]; }
+ (instancetype)sharedController { static LgLogicRemoteController *controller; static dispatch_once_t once; dispatch_once(&once, ^{ controller = [LgLogicRemoteController new]; }); return controller; }
- (NSArray *)messageResponders { return @[gSetPatterns, gStringPatterns ?: [HostileResponder new]]; }
// The shape Logic's keyCommands: builds (read from the binary: groups of "groupName" and "bindingsArray" pairs
// [number, name]), and what can be off in it: no bindings, a string where the array should be, a number for a
// name, pairs that are not arrays or carry no number, and the bare NSValue that took Logic down.
- (id)keyCommands:(BOOL)onlyAvailable {
	(void)onlyAvailable;
	return @[
		@{ @"groupName": @"Transport", @"bindingsArray": @[@[@3, @"Play"], [NSArray arrayWithObjects:@5, nil]] },
		@{ @"groupName": @7, @"bindingsArray": @"a string where the array should be" },
		@{ @"groupName": @"No bindings" },
		@{ @"groupName": @"Odd pairs", @"bindingsArray": @[@{ @"not": @"an array" }, @[], @[@"not a number", @"and a name"], @[@1, @"three", @"objects"] ] },
		[NSValue valueWithPointer:(__bridge void *)gQuiet],
	];
}
@end

#pragma mark - a dialog to answer (--dialogs)

// The host has no Logic dispatcher and no dialogs of its own. With --dialogs a stand-in dispatcher is exported — the
// probe takes it through FTMI_PROBE_DISPATCHER=ftmiHostDialogDispatcher, outside Logic only — whose command 1 asks a
// question in a modal alert and answers 1 once it has been answered, every other command answering 1 at once. And
// NSApplication gets what Logic's has for pressing a button in such a loop: -unilibAppManager, answering a double
// whose -performModalSessionButtonCell: takes the steps read from Logic (performClick: on the main thread in
// NSModalPanelRunLoopMode, then an empty event at the start of the queue). FTMI_HOST_APPMANAGER=missing|int takes
// the double away or gives its method another shape, for the probe's refusals: it has to press by its own steps then.

@interface HostAppManager : NSObject
@end
@implementation HostAppManager
@end

static void HostPress(id self, SEL _cmd, NSCell *cell) {
	(void)_cmd;
	[cell performSelectorOnMainThread:@selector(performClick:) withObject:self waitUntilDone:YES modes:@[NSModalPanelRunLoopMode]];
	[NSApp postEvent:[NSEvent otherEventWithType:13 location:NSZeroPoint modifierFlags:0 timestamp:0 windowNumber:0 context:nil subtype:6 data1:0 data2:0] atStart:YES];
}

static void HostPressNothing(id self, SEL _cmd, int number) { (void)self; (void)_cmd; (void)number; }

static id HostAppManagerGetter(id self, SEL _cmd) {
	(void)self; (void)_cmd;
	static HostAppManager *manager;
	static dispatch_once_t once;
	dispatch_once(&once, ^{ manager = [HostAppManager new]; });
	return manager;
}

// Event lists as Logic keeps them, for the probe's reader (FTMI_PROBE_REGISTRY=ftmiHostRegistry): a folder with one region
// and a track with one note. Commands 5…10 do to them what Logic's do — and what must not be taken for a change, or read.
typedef struct { const uint64_t *begin, *end, *capacity; } HostList;
typedef struct { const HostList **begin, **end; } HostRegistry;

static const uint64_t kOneRegion[] = { 0x0000870000000020, 0x0000040000000010, 0x890000010000009c, 0, 0x8800000000000010, 0, 0x8a06000000000600, 0, 0x8800000000000000, 0, 0x3fffffff000000f1, 0 };
static const uint64_t kSelected[] = { 0x0000870000000020, 0x8000040000000010, 0x890000010000009c, 0, 0x8800000000000010, 0, 0x8a06000000000600, 0, 0x8800000000000000, 0, 0x3fffffff000000f1, 0 };
static const uint64_t kTwoRegions[] = { 0x0000870000000020, 0x0000040000000010, 0x890000010000009c, 0, 0x8800000000000010, 0, 0x8a06000000000600, 0, 0x8800000000000000, 0,
	0x0000960000000020, 0x0000040000000010, 0x890000010000009e, 0, 0x8800000000000010, 0, 0x8a06000000000600, 0, 0x8800000000000000, 0, 0x3fffffff000000f1, 0 };
static const uint64_t kUndone[] = { 0x0000870000000020, 0x0000050000000010, 0x890000010000009c, 0, 0x8800000000000010, 0, 0x8a06000000000600, 0, 0x8800000000000000, 0, 0xbb00000000000000, 0, 0x3fffffff000000f1, 0 };	// an Undo adds an empty unit and leaves the mark of a moved region
static const uint64_t kNothing[] = { 0x3fffffff00000000, 0 };	// what an undone track leaves: an end mark of the other kind
static const uint64_t kOneNote[] = { 0x0000960000000090, 0x0100002841000000, 0x8000000000000089, 960, 0x3fffffff000000f1, 0 };
static const HostList kFolder = { kOneRegion, kOneRegion + 12, NULL }, kFolderSelected = { kSelected, kSelected + 12, NULL }, kFolderSplit = { kTwoRegions, kTwoRegions + 22, NULL }, kFolderUndone = { kUndone, kUndone + 14, NULL }, kStub = { kNothing, kNothing + 2, NULL };
static const HostList kTrack = { kOneNote, kOneNote + 6, NULL }, kTorn = { (const uint64_t *)0x10000, (const uint64_t *)0x20000, NULL };
static const HostList *gLists[4] = { NULL, &kFolder, &kTrack, NULL };
__attribute__((visibility("default"))) int ftmiHostOwned[] = { 1, 2, 3, -1 };	// 0 is nobody's: where a Copy puts its copy
static HostRegistry gHostLists = { gLists, gLists + 4 };
__attribute__((visibility("default"))) HostRegistry *ftmiHostRegistry = &gHostLists;

static void HostEdit(int number) {
	if (number == 5) gLists[1] = &kFolderSplit;	// a split: a region more
	if (number == 6) { gLists[1] = NULL; gLists[3] = &kFolderUndone; gLists[0] = &kStub; }	// its undo: the list as it was, under another number
	if (number == 7) gLists[3] = &kFolderSelected;	// selecting: no change
	if (number == 10) gLists[0] = &kFolderSplit;	// a Copy: regions, and not the song's
	if (number == 8) gLists[2] = &kTorn;	// a list that leads nowhere
	if (number == 9) ftmiHostRegistry = (HostRegistry *)0x10;	// no lists at all
}

__attribute__((visibility("default"))) int ftmiHostDialogDispatcher(int number, int unused, int unused2, int unused3) {
	(void)unused; (void)unused2; (void)unused3;
	static NSAlert *kept;	// 3 and 4 ask in the same window every time, as Logic does
	HostEdit(number);
	if (number != 1 && number != 3 && number != 4) return 1;
	if (number != 1) [NSApp activateIgnoringOtherApps:YES];	// Logic does, before it asks
	if (number != 1 && kept) {
		[NSApp runModalForWindow:kept.window];
		[kept.window orderOut:nil];
		return 1;
	}
	NSAlert *alert = [[NSAlert alloc] init];
	alert.messageText = @"Split the note?";
	alert.informativeText = @"One note crosses the playhead position.";
	[alert addButtonWithTitle:@"Split"];
	[alert addButtonWithTitle:@"Cancel"].keyEquivalent = @"\x1b";
	[alert addButtonWithTitle:@"Keep it whole"];
	NSMatrix *choices = [[NSMatrix alloc] initWithFrame:NSMakeRect(0, 0, 220, 66) mode:NSRadioModeMatrix prototype:[NSButtonCell new] numberOfRows:3 numberOfColumns:1];
	NSArray *titles = @[@"Keep", @"Shorten", @"Split"];	// the shape of Logic's "Notes Crossing Split Point" (2026-12-22 07:57)
	[choices.cells enumerateObjectsUsingBlock:^(NSCell *cell, NSUInteger index, BOOL *stop) {
		(void)stop;
		NSButtonCell *radio = (NSButtonCell *)cell;
		radio.buttonType = NSButtonTypeRadio;
		radio.title = titles[index];
		radio.tag = (NSInteger)index;
		[radio setState:(NSControlStateValue)(index == 0 ? NSControlStateValueOn : NSControlStateValueOff)];
	}];
	[choices sizeToFit];
	alert.accessoryView = choices;
	[alert layout];
	if (number != 1) {
		kept = alert;
		if (number == 4) {	// the user closes the question, and it comes up again: Logic's own word is all there is to tell
			[NSApp performSelector:@selector(abortModal) withObject:nil afterDelay:1.0 inModes:@[NSModalPanelRunLoopMode]];
			[NSApp runModalForWindow:alert.window];
			[NSNotificationCenter.defaultCenter postNotificationName:@"CLgEndedModalSessionNotification" object:nil];
		}
		return ftmiHostDialogDispatcher(3, 0, 0, 0);
	}
	[NSApp runModalForWindow:alert.window];
	printf("dialog answered: choice tag %ld\n", (long)choices.selectedTag);	// what a host reads from its dialog
	fflush(stdout);
	return 1;	// ran, whatever was answered
}

static void NameDialogDoubles(void) {
	[NSApplication sharedApplication];
	[NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
	[NSNotificationCenter.defaultCenter addObserverForName:NSApplicationDidBecomeActiveNotification object:nil queue:nil usingBlock:^(NSNotification *note) {
		(void)note;
		printf("became active\n");	// took the focus from whatever the user was in
		fflush(stdout);
	}];
	NSString *shape = NSProcessInfo.processInfo.environment[@"FTMI_HOST_APPMANAGER"] ?: @"ok";
	if (![shape isEqualToString:@"missing"]) class_addMethod(object_getClass(NSApp), sel_registerName("unilibAppManager"), (IMP)HostAppManagerGetter, "@@:");
	if ([shape isEqualToString:@"ok"]) class_addMethod([HostAppManager class], @selector(performModalSessionButtonCell:), (IMP)HostPress, "v@:@");
	if ([shape isEqualToString:@"int"]) class_addMethod([HostAppManager class], @selector(performModalSessionButtonCell:), (IMP)HostPressNothing, "v@:i");
}

static void RemoveArgument(int *argc, const char **argv, int index) {	// closes the gap, the way --hostile always did
	for (int j = index; j < *argc; j++) argv[j] = argv[j + 1];
	(*argc)--;
}

int main(int argc, const char **argv) {
	@autoreleasepool {
		int failures = 0;
		OSStatus err = noErr;
		AudioComponentDescription desc = { 'aufx', 'FtBr', 'Ftmi', 0, 0 };
		AudioComponent component = NULL;
		for (int i = 1; i < argc;) {	// --hostile and --dialogs, wherever they stand: name the doubles into the process
			if (strcmp(argv[i], "--hostile") == 0) {
				[MAPeerRouter sharedRouter];
				[[MAPeerRouter sharedRouter] routings];
				RemoveArgument(&argc, argv, i);
				continue;
			}
			if (strcmp(argv[i], "--dialogs") == 0) {
				NameDialogDoubles();
				RemoveArgument(&argc, argv, i);
				continue;
			}
			i++;
		}
		if (argc > 2 && strcmp(argv[1], "--bundle") == 0) {
			// exercise a freshly built bundle without installing it where Logic could rescan it
			void *handle = dlopen(argv[2], RTLD_NOW | RTLD_LOCAL);
			if (!handle) { printf("dlopen failed: %s\n", dlerror()); return 2; }
			AudioComponentFactoryFunction factory = (AudioComponentFactoryFunction)dlsym(handle, "FTMIBridgeFactory");
			if (!factory) { printf("FTMIBridgeFactory not exported\n"); return 2; }
			component = AudioComponentRegister(&desc, CFSTR("FTMIBridge (from path)"), 1, factory);
			argc -= 2;
			argv += 2;
	} else {
		// the system's Audio Unit registry catches up with a freshly (re)installed bundle asynchronously
		for (int attempt = 0; attempt < 40 && component == NULL; attempt++) {
			component = AudioComponentFindNext(NULL, &desc);
			if (!component) usleep(250000);
		}
	}
		if (!component) { printf("component aufx/FtBr/Ftmi is not available\n"); return 2; }
		AudioUnit au = NULL;
		err = AudioComponentInstanceNew(component, &au);
		CHECK(err == noErr && au != NULL, "instance created");
		if (!au) return 2;
		UInt32 size = 0;

		// ClassInfo: a dictionary the host releases, with CoreAudio's lower-case keys.
		err = AudioUnitGetPropertyInfo(au, kAudioUnitProperty_ClassInfo, kAudioUnitScope_Global, 0, &size, NULL);
		CHECK(err == noErr && size == sizeof(CFDictionaryRef), "class info is sized as a dictionary reference");
		CFDictionaryRef classInfo = NULL;
		size = sizeof classInfo;
		err = AudioUnitGetProperty(au, kAudioUnitProperty_ClassInfo, kAudioUnitScope_Global, 0, &classInfo, &size);
		#define InfoValue(key) (classInfo ? [(NSNumber *)[(__bridge NSDictionary *)classInfo objectForKey:(__bridge NSString *)CFSTR(key)] unsignedIntValue] : 0)
		UInt32 type = InfoValue("type"), subtype = InfoValue("subtype"), manufacturer = InfoValue("manufacturer");
		#undef InfoValue
		CHECK(err == noErr && type == 'aufx' && subtype == 'FtBr' && manufacturer == 'Ftmi', "class info dictionary carries the plist's type, subtype, manufacturer");
		if (classInfo) CFRelease(classInfo);	// exactly what the validator does with it
		size = 0;
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wnonnull"	// the NULL is the point: a size-only query must not write anything
		err = AudioUnitGetProperty(au, kAudioUnitProperty_ClassInfo, kAudioUnitScope_Global, 0, NULL, &size);
#pragma clang diagnostic pop
		CHECK(err == noErr && size == sizeof(CFDictionaryRef), "size-only query leaves outData alone");

		// Channel layout: mono and stereo only, and the input must follow the output.
		AUChannelInfo pairs[2] = { { 0, 0 }, { 0, 0 } };
		size = sizeof pairs;
		err = AudioUnitGetProperty(au, kAudioUnitProperty_SupportedNumChannels, kAudioUnitScope_Global, 0, pairs, &size);
		CHECK(err == noErr && size == sizeof pairs && pairs[0].inChannels == 1 && pairs[0].outChannels == 1 && pairs[1].inChannels == 2 && pairs[1].outChannels == 2, "supported channels are mono and stereo");
		AudioStreamBasicDescription format = Stereo(3);
		err = AudioUnitSetProperty(au, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output, 0, &format, sizeof format);
		CHECK(err == kAudioUnitErr_FormatNotSupported, "three-channel output rejected");
		err = AudioUnitSetProperty(au, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &format, sizeof format);
		CHECK(err == kAudioUnitErr_FormatNotSupported, "three-channel input rejected");
		format = Stereo(2);
		err = AudioUnitSetProperty(au, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output, 0, &format, sizeof format);
		CHECK(err == noErr, "output stream format set");
		AudioStreamBasicDescription untouched = { 0 };
		size = sizeof untouched;
		err = AudioUnitGetProperty(au, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &untouched, &size);
		CHECK(err == noErr && untouched.mSampleRate == 44100 && untouched.mChannelsPerFrame == 2, "input format stays at its default until the host sets it");
		AudioStreamBasicDescription mono = Stereo(1);
		err = AudioUnitSetProperty(au, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &mono, sizeof mono);
		CHECK(err == noErr, "mono input accepted on its own");
		err = AudioUnitInitialize(au);
		CHECK(err == kAudioUnitErr_FormatNotSupported, "mono input on a stereo output cannot initialize");
		err = AudioUnitSetProperty(au, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &format, sizeof format);
		CHECK(err == noErr, "matching input format accepted");

		// Property changes must reach listeners.
		err = AudioUnitAddPropertyListener(au, kAudioUnitProperty_MaximumFramesPerSlice, Listener, NULL);
		UInt32 maxFrames = kFrames;
		err = AudioUnitSetProperty(au, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &maxFrames, sizeof maxFrames);
		CHECK(err == noErr && gListenerCalls == 1, "setting maximum frames notifies the listener");
		err = AudioUnitRemovePropertyListenerWithUserData(au, kAudioUnitProperty_MaximumFramesPerSlice, Listener, NULL);
		maxFrames = 256;
		err = AudioUnitSetProperty(au, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &maxFrames, sizeof maxFrames);
		UInt32 readBack = 0;
		size = sizeof readBack;
		err = AudioUnitGetProperty(au, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &readBack, &size);
		CHECK(err == noErr && readBack == 256 && gListenerCalls == 1, "removed listener hears nothing, value read back");
		maxFrames = kFrames;	// back to the slice the render checks use
		AudioUnitSetProperty(au, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &maxFrames, sizeof maxFrames);

		AURenderCallbackStruct callback = { Upstream, NULL };
		err = AudioUnitSetProperty(au, kAudioUnitProperty_SetRenderCallback, kAudioUnitScope_Input, 0, &callback, sizeof callback);
		CHECK(err == noErr, "render callback installed on the input bus");

		AudioUnitParameterValue value = -1;
		err = AudioUnitGetParameter(au, 0, kAudioUnitScope_Global, 0, &value);
		CHECK(err == noErr && value == 1, "parameter 0 default");
		err = AudioUnitSetParameter(au, 0, kAudioUnitScope_Global, 0, 0.25, 0);
		err = AudioUnitGetParameter(au, 0, kAudioUnitScope_Global, 0, &value);
		CHECK(err == noErr && fabs(value - 0.25) < 1e-6, "parameter 0 set and read back");
		AudioUnitParameterInfo parameterInfo;
		size = sizeof parameterInfo;
		err = AudioUnitGetProperty(au, kAudioUnitProperty_ParameterInfo, kAudioUnitScope_Global, 0, &parameterInfo, &size);
		CHECK(err == noErr && strcmp(parameterInfo.name, "Gate") == 0 && (parameterInfo.flags & kAudioUnitParameterFlag_HasName) && CFStringCompare(parameterInfo.cfNameString, CFSTR("Bridge Gate"), 0) == kCFCompareEqualTo, "parameter info names the parameter");

		AUPreset preset = { -99, NULL };
		size = sizeof preset;
		err = AudioUnitGetProperty(au, kAudioUnitProperty_PresentPreset, kAudioUnitScope_Global, 0, &preset, &size);
		CHECK(err == noErr && preset.presetNumber == 0 && CFStringCompare(preset.presetName, CFSTR("Default"), 0) == kCFCompareEqualTo, "present preset read");
		AUPreset custom = { -1, CFStringCreateCopy(NULL, CFSTR("My setting")) };
		err = AudioUnitSetProperty(au, kAudioUnitProperty_PresentPreset, kAudioUnitScope_Global, 0, &custom, sizeof custom);
		CFRelease(custom.presetName);	// the host lets go of its reference; the unit must have kept its own
		preset = (AUPreset){ -99, NULL };
		size = sizeof preset;
		err = AudioUnitGetProperty(au, kAudioUnitProperty_PresentPreset, kAudioUnitScope_Global, 0, &preset, &size);
		CHECK(err == noErr && preset.presetNumber == -1 && preset.presetName && CFEqual(preset.presetName, CFSTR("My setting")), "a host-named setting survives the host letting go of it");
		AUPreset bogus = { -5, CFStringCreateCopy(NULL, CFSTR("nope")) };
		err = AudioUnitSetProperty(au, kAudioUnitProperty_PresentPreset, kAudioUnitScope_Global, 0, &bogus, sizeof bogus);
		CFRelease(bogus.presetName);
		CHECK(err == kAudioUnitErr_InvalidPropertyValue, "nonsense preset number rejected");

		AudioUnitParameterStringFromValue strings[3] = { { 0, NULL, NULL }, { 0, NULL, NULL }, { 0, NULL, NULL } };
		AudioUnitParameterValue zero = 0, one = 1, point = 0.5;
		strings[0].inValue = &zero, strings[1].inValue = &one, strings[2].inValue = NULL;
		size = sizeof strings[0];
		err = AudioUnitGetProperty(au, kAudioUnitProperty_ParameterStringFromValue, kAudioUnitScope_Global, 0, &strings[0], &size);
		err = AudioUnitGetProperty(au, kAudioUnitProperty_ParameterStringFromValue, kAudioUnitScope_Global, 0, &strings[1], &size);
		AudioUnitSetParameter(au, 0, kAudioUnitScope_Global, 0, point, 0);
		err = AudioUnitGetProperty(au, kAudioUnitProperty_ParameterStringFromValue, kAudioUnitScope_Global, 0, &strings[2], &size);
		Boolean named = strings[0].outString && strings[1].outString && strings[2].outString
			&& CFEqual(strings[0].outString, CFSTR("Off")) && CFEqual(strings[1].outString, CFSTR("On")) && CFEqual(strings[2].outString, CFSTR("On"));
		for (int i = 0; i < 3; i++) if (strings[i].outString) CFRelease(strings[i].outString);
		CHECK(err == noErr && named, "parameter values read as Off and On");

		err = AudioUnitAddRenderNotify(au, Notify, NULL);
		UInt32 bypass = 1;
		err = AudioUnitSetProperty(au, kAudioUnitProperty_BypassEffect, kAudioUnitScope_Global, 0, &bypass, sizeof bypass);
		CHECK(err == noErr, "render notify added, bypass set");

		err = AudioUnitInitialize(au);
		CHECK(err == noErr, "initialized");

		// AudioBufferList declares room for one buffer; a second one goes in the trailing struct.
		Float32 left[kFrames], right[kFrames];
		struct { AudioBufferList list; AudioBuffer second; } storage;
		AudioBufferList *data = &storage.list;
		data->mNumberBuffers = 2;
		data->mBuffers[0] = (AudioBuffer){ 1, sizeof left, left };
		data->mBuffers[1] = (AudioBuffer){ 1, sizeof right, right };
		AudioTimeStamp timeStamp = { .mFlags = kAudioTimeStampSampleTimeValid, .mSampleTime = 0 };
		AudioUnitRenderActionFlags flags = 0;
		(void)AudioUnitUninitialize(au);
		err = AudioUnitRender(au, &flags, &timeStamp, 0, kFrames, data);
		CHECK(err == kAudioUnitErr_Uninitialized, "render while uninitialized returns an error");
		AudioUnitInitialize(au);

		// An absent buffer is allowed (validators probe that way); the present ones are still filled.
		left[0] = -1;
		data->mBuffers[1].mData = NULL;
		err = AudioUnitRender(au, &flags, &timeStamp, 0, kFrames, data);
		CHECK(err == noErr && left[5] == 5, "render with an absent buffer survives and fills the rest");
		data->mBuffers[1].mData = right;
		err = AudioUnitRender(au, &flags, &timeStamp, 0, kFrames + 64, data);
		CHECK(err == kAudioUnitErr_TooManyFramesToProcess, "render beyond the maximum slice returns an error");

		err = AudioUnitRender(au, &flags, &timeStamp, 0, kFrames, data);
		Boolean ramp = true;
		for (UInt32 i = 0; i < kFrames; i++) ramp = ramp && left[i] == (Float32)i && right[i] == (Float32)i + 100000;
		CHECK(err == noErr && ramp && !(flags & kAudioUnitRenderAction_OutputIsSilence), "render passes upstream audio through untouched");
		CHECK(gNotifyCalls == 4, "render notify fired pre and post");

		// a 64-frame slice at the end of the same buffers, the way a host renders in pieces
		data->mBuffers[0] = (AudioBuffer){ 1, 64 * sizeof(Float32), left + 448 };
		data->mBuffers[1] = (AudioBuffer){ 1, 64 * sizeof(Float32), right + 448 };
		err = AudioUnitRender(au, &flags, &timeStamp, 0, 64, data);
		Boolean slice = true;
		for (UInt32 i = 0; i < 64; i++) slice = slice && left[448 + i] == (Float32)i && right[448 + i] == (Float32)i + 100000;
		CHECK(err == noErr && slice, "a 64-frame slice renders on its own");
		CHECK(gNotifyCalls == 6, "notify count adds up across the renders");

		err = AudioUnitReset(au, kAudioUnitScope_Global, 0);
		err = AudioUnitUninitialize(au);
		CHECK(err == noErr, "reset and uninitialized");
		err = AudioComponentInstanceDispose(au);
		CHECK(err == noErr, "disposed");

		// Pull model: instead of a callback the host connects one unit to another (auval's "make connection").
		AudioUnit source = NULL, sink = NULL;
		AudioComponentInstanceNew(component, &source);
		AudioComponentInstanceNew(component, &sink);
		UInt32 chainFrames = 128;
		AudioUnitSetProperty(source, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &chainFrames, sizeof chainFrames);
		AudioUnitSetProperty(sink, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &chainFrames, sizeof chainFrames);
		for (int unit = 0; unit < 2; unit++) {
			AudioUnit instance = unit ? sink : source;
			AudioUnitSetProperty(instance, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output, 0, &format, sizeof format);
			AudioUnitSetProperty(instance, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &format, sizeof format);
		}
		AURenderCallbackStruct feed = { Upstream, NULL };
		AudioUnitSetProperty(source, kAudioUnitProperty_SetRenderCallback, kAudioUnitScope_Input, 0, &feed, sizeof feed);
		AudioUnitConnection link = { source, 0, 0 };
		err = AudioUnitSetProperty(sink, kAudioUnitProperty_MakeConnection, kAudioUnitScope_Input, 0, &link, sizeof link);
		CHECK(err == noErr, "a connected upstream unit is accepted");
		AudioUnitInitialize(source);
		AudioUnitInitialize(sink);
		data->mBuffers[0] = (AudioBuffer){ 1, chainFrames * sizeof(Float32), left };
		data->mBuffers[1] = (AudioBuffer){ 1, chainFrames * sizeof(Float32), right };
		err = AudioUnitRender(sink, &flags, &timeStamp, 0, chainFrames, data);
		Boolean chained = true;
		for (UInt32 i = 0; i < chainFrames; i++) chained = chained && left[i] == (Float32)i && right[i] == (Float32)i + 100000;
		CHECK(err == noErr && chained, "audio pulled through a connected unit passes two bridges untouched");
		AudioUnitUninitialize(sink);
		AudioUnitUninitialize(source);
		AudioComponentInstanceDispose(sink);
		AudioComponentInstanceDispose(source);

		if (argc > 1) {
			NSTimeInterval until = NSDate.date.timeIntervalSince1970 + atoi(argv[1]);
			printf("host staying up %s s for bridge.py\n", argv[1]);
			fflush(stdout);
			// a running main loop, as a real host has, so the server's main-thread hop can be exercised
			while (NSDate.date.timeIntervalSince1970 < until)
				[NSRunLoop.mainRunLoop runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.1]];
		}
		return failures ? 1 : 0;
	}
}
