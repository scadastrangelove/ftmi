// Dedicated MCU endpoints. Only typed surface gestures can reach our own source.
// A bounded queue keeps parsing, logging and allocation off the CoreMIDI callback.
#include <CoreMIDI/CoreMIDI.h>
#include <CoreFoundation/CoreFoundation.h>
#include <os/lock.h>
#include <stdatomic.h>
#include <stdint.h>
#include <time.h>
#include <string.h>

typedef struct { uint64_t stamp; uint32_t first, second; } Frame;
enum { capacity = 8192 };
static Frame frames[capacity];
static os_unfair_lock gate = OS_UNFAIR_LOCK_INIT;
static unsigned count;
static atomic_uint losses;
static MIDIClientRef client;
static MIDIEndpointRef source, receiver;
static unsigned generation;

static void receive(const MIDIEventList *list, unsigned epoch) {
    if (!os_unfair_lock_trylock(&gate)) { atomic_fetch_add(&losses, 1); return; }
    if (epoch == generation) {
        uint64_t now = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        const MIDIEventPacket *p = list->packet;
        for (UInt32 i=0; i<list->numPackets; ++i, p=MIDIEventPacketNext(p)) {
            for (UInt32 j=0; j<p->wordCount; ) {
                UInt32 a=p->words[j++], type=a>>28;
                if (type>3 || (type==3 && j==p->wordCount)) {atomic_fetch_add(&losses,1); break;}
                UInt32 b=type==3 ? p->words[j++] : 0;
                if (type<2 || ((a>>24)&15)) continue;
                if (count<capacity) frames[count++]=(Frame){now,a,b};
                else {atomic_fetch_add(&losses,1); break;}
            }
        }
    }
    os_unfair_lock_unlock(&gate);
}

unsigned mcu_drain(Frame *out, unsigned max, unsigned *dropped, uint64_t *now) {
    os_unfair_lock_lock(&gate);
    unsigned n=count<max ? count:max;
    memcpy(out,frames,n*sizeof(Frame));
    *dropped=atomic_exchange(&losses,0)+count-n;
    *now=clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    count=0;
    os_unfair_lock_unlock(&gate);
    return n;
}

static unsigned reset(void) {
    os_unfair_lock_lock(&gate);
    count=0;
    atomic_store(&losses,0);
    unsigned epoch=++generation;
    os_unfair_lock_unlock(&gate);
    return epoch;
}

int32_t mcu_close(void) {
    if (!client) return 0;
    OSStatus rc=MIDIClientDispose(client);
    if (!rc) { client=source=receiver=0; reset(); }
    return rc;
}

#define NAME CFSTR("FTMI MCU")
static int conflict(void) {
    for (int dir=0; dir<2; ++dir) {
        ItemCount n=dir ? MIDIGetNumberOfDestinations():MIDIGetNumberOfSources();
        for (ItemCount i=0; i<n; ++i) {
            MIDIEndpointRef e=dir ? MIDIGetDestination(i):MIDIGetSource(i);
            CFStringRef name=NULL;
            if (!MIDIObjectGetStringProperty(e,kMIDIPropertyName,&name) && name) {
                Boolean duplicate=CFEqual(name,NAME);
                CFRelease(name);
                if (duplicate) return 1;
            }
        }
    }
    return 0;
}

// Stable, distinct IDs let Logic remember the two ports. Never adopt another client's ports.
int32_t mcu_open(void) {
    if (client) return 0;
    if (conflict()) return -2;
    unsigned epoch=reset();
    OSStatus rc=MIDIClientCreateWithBlock(NAME,&client,NULL);
    if (!rc) rc=MIDIDestinationCreateWithProtocol(client,NAME,kMIDIProtocol_1_0,&receiver,
        ^(const MIDIEventList *list, void *ctx) { receive(list,epoch); });
    if (!rc) rc=MIDIObjectSetIntegerProperty(receiver,kMIDIPropertyUniqueID,0x46544d44);
    if (!rc) rc=MIDISourceCreateWithProtocol(client,NAME,kMIDIProtocol_1_0,&source);
    if (!rc) rc=MIDIObjectSetIntegerProperty(source,kMIDIPropertyUniqueID,0x46544d53);
    if (rc) mcu_close();
    return rc;
}

#ifdef SELFTEST
static MIDIPortRef testOutput;
#endif

static int32_t emit(const UInt32 *words, unsigned n) {
    if (!n || n>3) return -50;
#ifndef SELFTEST
    if (!source) return -50;
#endif
    MIDIEventList list;
    MIDIEventPacket *p=MIDIEventListInit(&list,kMIDIProtocol_1_0);
    if (!MIDIEventListAdd(&list,sizeof(list),p,0,n,words)) return -50;
#ifdef SELFTEST
    return MIDISendEventList(testOutput,receiver,&list);
#else
    return MIDIReceivedEventList(source,&list);
#endif
}

static int32_t press(unsigned key) {
    UInt32 words[]={0x2090007fU | (key<<8), 0x20900000U | (key<<8)};
    return emit(words,2);
}

int32_t mcu_switch(int slot, int solo) {
    if (slot<1 || slot>8 || (solo!=0 && solo!=1)) return -50;
    return press((solo ? 8:16)+slot-1);
}

int32_t mcu_fader(int slot, int raw) {
    if (slot<1 || slot>8 || raw<0 || raw>16383) return -50;
    UInt32 word=0x20e00000U | ((slot-1)<<16) | ((raw & 127)<<8) | (raw>>7);
    return emit(&word,1);
}

int32_t mcu_turn(int slot, int distance) {
    if (slot<1 || slot>8 || distance==0 || distance < -15 || distance>15) return -50;
    UInt32 word=0x20b01000U | ((slot-1)<<8) | (distance<0 ? 64-distance : distance);
    return emit(&word,1);
}

int32_t mcu_page(int key) {
    // Only the eight V-Pot buttons, Pan, Plug-in, Instrument, bank keys, Name/Value and page arrows.
    if ((key>=0x20 && key<=0x27) || key==0x2a || key==0x2b || key==0x2d ||
        key==0x2e || key==0x2f || key==0x34 || key==0x62 || key==0x63) return press(key);
    return -50;
}

#ifdef SELFTEST
#include <unistd.h>
int main(void) {
    unsigned epoch=reset();
    MIDIPortRef output;
    if (MIDIClientCreateWithBlock(CFSTR("FTMI test"),&client,NULL) ||
        MIDIDestinationCreateWithProtocol(client,CFSTR("FTMI private test"),kMIDIProtocol_1_0,&receiver,
        ^(const MIDIEventList *list, void *ctx){receive(list,epoch);}) ||
        MIDIObjectSetIntegerProperty(receiver,kMIDIPropertyPrivate,1) ||
        MIDIOutputPortCreate(client,CFSTR("test"),&output)) return 1;
    MIDIEventList list;
    MIDIEventPacket *packet=MIDIEventListInit(&list,kMIDIProtocol_1_0);
    UInt32 words[]={0x20e10040,0x2090107f,0x30160000,0x66141200,0x30344261,0x73730000};
    if (!MIDIEventListAdd(&list,sizeof(list),packet,0,6,words) ||
        MIDISendEventList(output,receiver,&list)) return 2;
    Frame f[4]; unsigned n=0, dropped; uint64_t now;
    for (int i=0; i<200 && n<4; ++i) {
        usleep(10000);
        n+=mcu_drain(f+n,4-n,&dropped,&now);
        if (dropped) return 3;
    }
    if (n!=4 || f[0].first!=words[0] || f[1].first!=words[1] ||
        f[2].first!=words[2] || f[2].second!=words[3] ||
        f[3].first!=words[4] || f[3].second!=words[5]) return 4;
    // Check exact wire data on the private loop. No public source exists in this build.
    testOutput=output;
    if (!mcu_fader(9,1) || !mcu_fader(0,1) || !mcu_fader(1,16384) || !mcu_fader(1,-1) ||
        !mcu_turn(0,1) || !mcu_turn(1,0) || !mcu_turn(1,-16) || !mcu_turn(1,16) ||
        !mcu_page(0x2c) || !mcu_page(0x5f)) return 5;
    if (mcu_fader(8,8193) || mcu_turn(1,-15) || mcu_turn(8,15) || mcu_page(0x2f)) return 6;
    Frame reply[6];
    n=0;
    for (int i=0; i<200 && n<5; ++i) {
        usleep(10000);
        n+=mcu_drain(reply+n,6-n,&dropped,&now);
        if (dropped) return 7;
    }
    const UInt32 expected[]={0x20e70140,0x20b0104f,0x20b0170f,0x20902f7f,0x20902f00};
    if (n!=5) return 8;
    for (unsigned i=0;i<5;++i) if (reply[i].first!=expected[i]) return 9;
    return mcu_close()!=0;
}
#endif
