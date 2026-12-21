#include <CoreMIDI/CoreMIDI.h>
#include <CoreFoundation/CoreFoundation.h>
#include <dispatch/dispatch.h>
#include <stdint.h>

// Called serially by the MCP server. Nothing is published until the port is explicitly opened.
static MIDIClientRef client;
static MIDIEndpointRef source;

static OSStatus configureCC(MIDIEventList *list, int slot, int value) {
    if (slot < 1 || slot > 4 || value < 0 || value > 127) return -50;
    // MIDI 1.0 UMP, group 0, control change on channel 16, CC 80–83.
    UInt32 message = 0x20BF0000U | ((UInt32)(79 + slot) << 8) | (UInt32)value;
    MIDIEventPacket *start = MIDIEventListInit(list, kMIDIProtocol_1_0);
    return MIDIEventListAdd(list, sizeof(*list), start, 0, 1, &message) == NULL ? -50 : noErr;
}

int32_t logic_midi_open(void) {
    if (source) return noErr;
    OSStatus rc = MIDIClientCreateWithBlock(CFSTR("Logic MCP"), &client, NULL);
    if (!rc) {
        rc = MIDISourceCreateWithProtocol(client, CFSTR("Logic MCP Controls"), kMIDIProtocol_1_0, &source);
        if (rc) { MIDIClientDispose(client); client = 0; }
    }
    return rc;
}
int32_t logic_midi_is_open(void) { return source != 0; }
int32_t logic_midi_close(void) {
    if (!client) return noErr;
    OSStatus rc = MIDIClientDispose(client);
    if (!rc) { source = 0; client = 0; }
    return rc;
}
int32_t logic_midi_send(int slot, int value) {
    if (!source) return -1;
    MIDIEventList list;
    OSStatus rc = configureCC(&list, slot, value);
    return rc ? rc : MIDIReceivedEventList(source, &list);
}

#ifdef SELFTEST
// Send only to this test's own private receiver, never to Logic or an external endpoint.
int main(void) {
    MIDIClientRef test;
    MIDIEndpointRef receiver;
    MIDIPortRef output;
    MIDIEventList list;
    if (configureCC(&list, 0, 64) == noErr || configureCC(&list, 2, 128) == noErr) return 1;
    if (MIDIClientCreateWithBlock(CFSTR("Logic MCP self-test"), &test, NULL)) return 2;
    dispatch_semaphore_t done=dispatch_semaphore_create(0);
    __block UInt32 word=0;
    OSStatus rc=MIDIDestinationCreateWithProtocol(test, CFSTR("MCP self-test only"), kMIDIProtocol_1_0,
        &receiver, ^(const MIDIEventList *events, void *ctx) {
            if (events->numPackets && events->packet[0].wordCount) {
                word=events->packet[0].words[0];
                dispatch_semaphore_signal(done);
            }
        });
    if (rc || MIDIObjectSetIntegerProperty(receiver,kMIDIPropertyPrivate,1)) return 3;
    if (MIDIOutputPortCreate(test,CFSTR("Test send"),&output)) return 4;
    for (int i=1;i<=4;i++) {
        int value = (i-1)*42 + (i == 4);
        if (configureCC(&list, i, value) || MIDISendEventList(output, receiver, &list)) return 5;
        if (dispatch_semaphore_wait(done,dispatch_time(DISPATCH_TIME_NOW, 2*NSEC_PER_SEC))) return 6;
        UInt32 expected=0x20BF5000U + ((i-1)<<8) + value;
        if (word!=expected) return 7;
    }
    MIDIClientDispose(test);
    return 0;
}
#endif
