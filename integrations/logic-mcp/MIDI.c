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

// Narrow channel-voice API for auditioning a software instrument. No transport,
// SysEx, device setup or patch selection. CC11 and bend are optional expression.
int32_t logic_midi_voice(int status, int a, int b) {
    if (!source || status < 0x80 || status > 0xef || a < 0 || a > 127 || b < 0 || b > 127) return -50;
    int type = status >> 4;
    if (type != 8 && type != 9 && type != 14 && !(type == 11 && a == 11)) return -50;
    UInt32 message = 0x20000000U | ((UInt32)status << 16) | ((UInt32)a << 8) | (UInt32)b;
    MIDIEventList list;
    MIDIEventPacket *p = MIDIEventListInit(&list, kMIDIProtocol_1_0);
    if (!MIDIEventListAdd(&list, sizeof(list), p, 0, 1, &message)) return -50;
    return MIDIReceivedEventList(source, &list);
}

#include <mach/mach_time.h>
#include <mach/mach.h>
#include <pthread.h>
#include <math.h>

typedef struct { double at; int status, a, b; } FTMIEvent;
typedef struct { const FTMIEvent *events; int count; double started, late; int error; } FTMITake;

static void *playTake(void *arg) {
    FTMITake *take = arg;
    pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
    uint8_t held[16][128] = {{0}}, bend[16] = {0}, expression[16] = {0};
    mach_timebase_info_data_t info;
    mach_timebase_info(&info);
    double units = 1e9 * info.denom / info.numer;
    // Bound the timing policy to this short-lived thread. No allocation, I/O
    // other than CoreMIDI, or work on behalf of the Python host in the loop.
    thread_time_constraint_policy_data_t scheduling = {
        .period = (uint32_t)(units * .010), .computation = (uint32_t)(units * .0005),
        .constraint = (uint32_t)(units * .004), .preemptible = 1
    };
    thread_policy_set(pthread_mach_thread_np(pthread_self()), THREAD_TIME_CONSTRAINT_POLICY,
                      (thread_policy_t)&scheduling, THREAD_TIME_CONSTRAINT_POLICY_COUNT);
    uint64_t origin = mach_absolute_time();
    take->started = origin / units;
    for (int i=0; i<take->count; i++) {
        const FTMIEvent *e = &take->events[i];
        if (!isfinite(e->at) || e->at<0 || e->at>90) { take->error=-50; break; }
        uint64_t due = origin + (uint64_t)(units * e->at);
        while (mach_absolute_time()<due) mach_wait_until(due);
        double delay = (mach_absolute_time()-due) / units;
        if (delay>take->late) take->late=delay;
        if (delay>.12) {take->error=-2; break;}
        int c=e->status & 15, type=e->status>>4;
        take->error=logic_midi_voice(e->status,e->a,e->b);
        if (take->error) break;
        if (type==9 || type==8) held[c][e->a] = type==9 && e->b;
        if (type==11) expression[c]=1;
        if (type==14) bend[c]=1;
    }
    for (int c=0;c<16;c++) {
        for (int i=0;i<128;i++) if (held[c][i] && logic_midi_voice(128+c,i,0)) take->error=-3;
        if (bend[c] && logic_midi_voice(224+c,0,64)) take->error=-3;
        if (expression[c] && logic_midi_voice(176+c,11,127)) take->error=-3;
    }
    return NULL;
}
int32_t logic_midi_play(const FTMIEvent *events,int count,double *start,double *late) {
    if (!source || !events || !start || !late || count<1 || count>30000) return -50;
    FTMITake take = {events,count,0,0,0};
    pthread_t thread;
    if (pthread_create(&thread,NULL,playTake,&take)) return -4;
    pthread_join(thread,NULL);
    *start=take.started;
    *late=take.late;
    return take.error;
}
