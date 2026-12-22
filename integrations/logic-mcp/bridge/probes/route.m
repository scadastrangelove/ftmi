// route: Logic Remote commands without a remote — hand a message to Logic's own Logic Remote responders,
// the way MACore's -[MAPeerRouter routeMessage:withArgument:fromPeer:] does for a connected Logic Remote:
// on the main thread, to every responder of every pattern that is a prefix of the address, that is active.
// Or, for the transport, one command of Logic itself by number.
//
//   argument: "dry"                        what is registered right now (read-only, creates nothing)
//             "state"                      the transport buttons' states (14 is Play: 1 = playing)
//             "undo"                       JSON: one reading — Logic's own undo label, the Edit menu's Undo/Redo, the transport
//             "send <address> <json>"      one Logic Remote message; the argument is parsed as json, a bare word is a string
//             "key <number>"               JSON: one key command of Logic by its own number (3 Play, 4 Pause, 5 Stop, 574 Split and
//                                          761 Undo were checked live; the table is remote/data/logic-10.6.2-key-commands.tsv)
//             "keyseq <n,n,…> [gap] [cancel]" JSON: up to eight in a row, 1.2 s apart by default — an action and its Undo
//                                          with nothing in between. Per command: "rc" (exactly 1 = executed; anything
//                                          else = refused) and the undo stacks before and after it. Nothing is sent while
//                                          a modal dialog is open. A dialog a command raises does not keep the call
//                                          waiting: it returns "pending" with what the dialog says and the rest waits for
//                                          "answer"; "cancel" presses the dialog's Cancel button right away instead
//             "dialog"                     JSON: the modal dialog that is open now — token, title, text, buttons — or none
//             "answer <default|cancel|<index>> token=<token> [choice=<index|title>] [wait]"   JSON: press that button of the open
//                                          dialog — only if it is still the one the token was read from, else nothing — the
//                                          way Logic presses it for a Logic Remote, after picking that choice where the dialog
//                                          offers any; then, for up to "wait" seconds (6), what the command did next
//             "outcome [wait]"             JSON: what became of the sequence — its outcome, or that it still waits in a dialog
//
// Every command reports the transport state about a second later. Logic's handlers are not idempotent:
// "/transport/pauseplay" runs Pause and Play back to back, and while the transport runs that is a race
// (2026-12-22: once it resumed, once it stopped) — a command counts as done only when its effect is read back.
//
// Why from inside: over the network Logic 10.6.2 comes to the front on every command, and says little of what one did.
//
// Rules this probe keeps (the first version broke the first two and took Logic down on 2026-12-22 00:18):
//   - the routing table keeps, per pattern, a bare NSValue for the first responder and an array of them
//     only from the second on (MACore's registerObject:): nothing is asked for a "count" unless it has one;
//   - getters that answer numbers are called with their own type, never boxed as objects;
//   - the responders are raw addresses: looked at through the kernel before they are followed;
//   - everything runs under @try inside a block of our own on the main queue, so an exception thrown by
//     a responder comes back as text instead of ending Logic;
//   - Logic's dispatcher is called only after its first instructions were matched against this build.

#import <AppKit/AppKit.h>
#import <CommonCrypto/CommonDigest.h>
#import <dlfcn.h>
#import <mach-o/dyld.h>
#import <objc/message.h>
#import <objc/runtime.h>
#import <mach/mach.h>
#import <string.h>
#import <unistd.h>

static const NSInteger kProtocolVersion = 8;	// what Logic 10.6.2 advertises
static const NSTimeInterval kMainTimeout = 5;	// how long the bridge thread waits for the main thread
static const NSTimeInterval kSettle = 1.0;		// how long a command gets before its effect is read
static const NSInteger kTransportButtons[] = {11, 12, 13, 14};	// the ones that exist in this transport bar; 14 is Play

// Logic's key command dispatcher (C, unnamed): what -[LgLogicRemoteMessageRouter routeMessage:withArgument:]
// itself calls for "/transport/pauseplay" — (4, 0, 2, 0) then (3, 0, 2, 0). Known by its first twelve instructions,
// so the probe refuses in any other build — and in the test host of the gate. Twelve, because fewer say nothing: the
// first two (all that was compared until 2026-12-22) open 436 functions of 10.6.2, the first eight 7, twelve only this one.
static const uintptr_t kDispatcherAddress = 0x1007aaa4c;
static const uint32_t kDispatcherSignature[] = {
	0xd10183ff, 0xa90167fa, 0xa9025ff8, 0xa90357f6, 0xa9044ff4, 0xa9057bfd,
	0x910143fd, 0xaa0303f3, 0xaa0203f6, 0xaa0103f4, 0xaa0003f5, 0x97ffce49,
};

static Boolean SafeRead(uintptr_t address, void *buffer, size_t size) {
	if (address < 0x1000) return false;
	vm_size_t copied = 0;
	kern_return_t result = vm_read_overwrite(mach_task_self(), (vm_address_t)address, (vm_size_t)size, (vm_address_t)buffer, &copied);
	return result == KERN_SUCCESS && copied == size;
}

static SEL Selector(NSString *name) { return NSSelectorFromString(name); }

static id Get(id object, NSString *name) {	// a getter that answers an object; nil when the receiver is nil or silent
	if (!object || ![object respondsToSelector:Selector(name)]) return nil;
	return ((id (*)(id, SEL))objc_msgSend)(object, Selector(name));
}

static BOOL GetBool(id object, NSString *name) {	// a getter that answers a number
	if (!object || ![object respondsToSelector:Selector(name)]) return NO;
	return ((BOOL (*)(id, SEL))objc_msgSend)(object, Selector(name));
}

static NSInteger GetInteger(id object, NSString *name) {
	if (!object || ![object respondsToSelector:Selector(name)]) return 0;
	return ((NSInteger (*)(id, SEL))objc_msgSend)(object, Selector(name));
}

static unsigned long Count(id collection) {
	return [collection respondsToSelector:@selector(count)] ? (unsigned long)[collection count] : 0;
}

static NSString *Name(id object) {
	return object ? NSStringFromClass(object_getClass(object)) : @"(nil)";
}

static NSString *Shape(id value) {	// the class, and the count for whatever keeps one
	if (!value) return @"(nil)";
	NSString *name = Name(value);
	return [value respondsToSelector:@selector(count)] ? [NSString stringWithFormat:@"%@[%lu]", name, (unsigned long)[value count]] : name;
}

static NSString *Patterns(id responder) {	// whatever "addressPatterns" answers, described, not assumed to be an array
	id patterns = Get(responder, @"addressPatterns");
	return [patterns isKindOfClass:NSArray.class] ? [patterns componentsJoinedByString:@" | "] : Shape(patterns);
}

static NSString *Shorten(id object) {
	NSString *text = [object description] ?: @"(nil)";
	return text.length > 300 ? [[text substringToIndex:300] stringByAppendingString:@"…"] : text;
}

// The live objects behind one entry of the routing table: a bare NSValue, or an array of them.
static NSArray *Responders(id entry) {
	NSArray *boxes = [entry isKindOfClass:NSArray.class] ? entry : [entry isKindOfClass:NSValue.class] ? @[entry] : @[];
	NSMutableArray *objects = [NSMutableArray array];
	for (NSValue *box in boxes) {
		id object = [box nonretainedObjectValue];
		if (!object && [box respondsToSelector:@selector(pointerValue)]) {	// however the box was made
			void *pointer = ((void *(*)(id, SEL))objc_msgSend)(box, @selector(pointerValue));
			object = pointer ? (__bridge id)pointer : nil;	// Logic's own object, held by Logic; ours only while in use
		}
		uintptr_t isa = 0;
		if (object && SafeRead((uintptr_t)object, &isa, sizeof isa)) [objects addObject:object];
	}
	return objects;
}

static id SyntheticPeer(void) {	// what a responder may ask about the sender; classes by name, so the probe also loads elsewhere
	Class peerIDClass = NSClassFromString(@"MCPeerID");
	Class peerClass = NSClassFromString(@"MAPeer");
	if (![peerIDClass instancesRespondToSelector:Selector(@"initWithDisplayName:")] || ![peerClass respondsToSelector:Selector(@"peerWithPeerID:type:andProtocolVersion:")]) return nil;
	id peerID = ((id (*)(id, SEL, id))objc_msgSend)(peerIDClass, @selector(alloc), nil);
	peerID = ((id (*)(id, SEL, id))objc_msgSend)(peerID, Selector(@"initWithDisplayName:"), @"scadasl FTMI");
	return ((id (*)(id, SEL, id, NSInteger, NSInteger))objc_msgSend)(peerClass, Selector(@"peerWithPeerID:type:andProtocolVersion:"), peerID, 0, kProtocolVersion);
}

static NSString *TransportState(void);
static void *Dispatcher(void);	// defined below: Logic's key command dispatcher, recognised by its first instructions
static NSString *WindowDescription(NSWindow *window);

// The main thread, under @try; the report comes back once the transport was read kSettle seconds after the work.
static NSString *OnMain(void (^work)(NSMutableString *report)) {
	__block NSString *outcome = @"";
	dispatch_semaphore_t done = dispatch_semaphore_create(0);
	dispatch_async(dispatch_get_main_queue(), ^{
		NSMutableString *report = [NSMutableString string];
		@try {
			work(report);
		} @catch (NSException *exception) {
			[report appendFormat:@"STOPPED: Logic raised %@: %@\n", exception.name, exception.reason];
		}
		dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(kSettle * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
			@try {
				[report appendFormat:@"transport after %.0f ms: %@\n", kSettle * 1000, TransportState()];
			} @catch (NSException *exception) {
				[report appendFormat:@"transport state not readable: %@: %@\n", exception.name, exception.reason];
			}
			outcome = report;
			dispatch_semaphore_signal(done);
		});
	});
	if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, (int64_t)((kSettle + kMainTimeout) * NSEC_PER_SEC)))) return [outcome stringByAppendingString:@"(the main thread did not get to it in time)\n"];
	return outcome;
}

static NSString *TransportState(void) {	// the main thread: the bar of whichever window carries a song
	NSMutableString *s = [NSMutableString string];
	for (NSWindow *window in NSApp.windows) {
		id bar = Get(window.windowController, @"transportBarView");
		SEL selector = Selector(@"transportButtonStateForTransportBtnID1:");
		if (![bar respondsToSelector:selector]) continue;
		for (NSUInteger i = 0; i < sizeof kTransportButtons / sizeof *kTransportButtons; i++)
			[s appendFormat:@"%s%ld=%ld", s.length ? " " : "", (long)kTransportButtons[i], ((NSInteger (*)(id, SEL, NSInteger))objc_msgSend)(bar, selector, kTransportButtons[i])];
		break;
	}
	return s.length ? s : @"(no transport bar)";
}

// Logic's own record of the top of its undo stack: what it pushes to a Logic Remote through setUndoLabel:.
// Unlike the Edit menu — whose titles were seen to lag a step behind (2026-12-22 02:04) — it does not depend on
// menu validation. Only a getter whose encoding says "object, no arguments" is called.
static NSString *RemoteUndoLabel(void) {
	Class cls = NSClassFromString(@"LgLogicRemoteController");
	Method shared = cls ? class_getClassMethod(cls, Selector(@"sharedController")) : NULL;
	const char *types = shared ? method_getTypeEncoding(shared) : NULL;
	if (!types || types[0] != '@') return @"(no controller)";
	id controller = ((id (*)(id, SEL))objc_msgSend)(cls, Selector(@"sharedController"));
	SEL selector = Selector(@"undoLabel");
	if (![controller respondsToSelector:selector]) return @"(no undoLabel)";
	Method method = class_getInstanceMethod([controller class], selector);
	types = method ? method_getTypeEncoding(method) : NULL;
	if (!types) return @"(undoLabel has no encoding)";
	const char *p = types + 1;
	if (*p == '"') p = strchr(p + 1, '"') ? strchr(p + 1, '"') + 1 : p;
	while (*p >= '0' && *p <= '9') p++;
	if (*p++ != '@') return [NSString stringWithFormat:@"(undoLabel answers %s)", types];	// self
	while (*p >= '0' && *p <= '9') p++;
	if (*p++ != ':') return [NSString stringWithFormat:@"(undoLabel takes something: %s)", types];
	while (*p >= '0' && *p <= '9') p++;
	if (*p) return [NSString stringWithFormat:@"(undoLabel takes something: %s)", types];
	id label = ((id (*)(id, SEL))objc_msgSend)(controller, selector);
	return [label isKindOfClass:NSString.class] ? label : Shape(label);
}

// ---- the model ---------------------------------------------------------------------------------------
// What a command did is read from what Logic holds, not from what it says: every event list of the project — regions in
// the lists of the folders, notes and controllers in those of the tracks — counted and hashed.
// Undo labels stay as the second level, for the day this cannot be read: they fall silent when Logic is not in front.
//
// Reads only, all of them through the kernel, about a millisecond for 55 lists. Any shape that is not the known one makes
// the whole snapshot nil: a part of the model would look like a change. Only in the build whose dispatcher was recognised.
//   regions, notes, events   heads of type 0x20/0x24, 0x90…0x9f, and all others but the end mark
//   digest                   of all lists, in whatever order they are registered: an Undo registers the restored list
//                            anew. Two marks are not changes, both in a head's second word: bit 63, selected
//                            (22.12 14:05), and bit 40 of a region, which a Nudge sets and its Undo leaves (22.12 16:20)
//   tracks                   live entries of the track table, hidden ones (automation, folders, one per region) included
// Only lists of the song itself: the clipboard's are left out (OwnedLists).
// Not in here: mixer, plug-ins, whatever is not an event.
static const uintptr_t kRegistryAddress = 0x102208888;	// a pointer to {begin, end} of the event lists, by number
static const uint64_t kModelBytes = 64u << 20;	// more than that is not read while Logic's main thread waits

static uintptr_t LogicSlide(void);
static void *HostSymbol(const char *variable);

static uintptr_t RegistrySlot(void) {
	uintptr_t hook = (uintptr_t)HostSymbol("FTMI_PROBE_REGISTRY");	// the test host's; nil in Logic
	if (hook) return hook;
	return LogicSlide() && !HostSymbol("FTMI_PROBE_DISPATCHER") && Dispatcher() ? kRegistryAddress + LogicSlide() : 0;
}

static uint64_t Mix(uint64_t hash, uint64_t word) {
	hash = (hash ^ word) * 0x9e3779b97f4a7c15u;
	return hash ^ (hash >> 29);
}

// The numbers of the event lists the song itself owns: those of its track table (CSong+0xa30 is the master sequence, its
// +0x228 a vector of 16-byte entries, a CTrack in each) and of its service tracks (+0x318). The clipboard keeps its copies
// in the same registry, owned by nobody (22.12 18:40: a Copy looked like two regions more). nil when it cannot be read.
static NSIndexSet *OwnedLists(NSUInteger *tracks) {
	NSMutableIndexSet *owned = [NSMutableIndexSet indexSet];
	const int *host = HostSymbol("FTMI_PROBE_OWNED");	// the test host has no song: a list of numbers up to -1
	if (host) { for (; *host >= 0; host++) [owned addIndex:(NSUInteger)*host]; *tracks = owned.count; return owned; }
	id document = nil;
	for (NSWindow *window in NSApp.windows)
		if (window.windowController.document) { document = window.windowController.document; break; }
	SEL selector = Selector(@"song");
	Method method = document ? class_getInstanceMethod([document class], selector) : NULL;
	const char *types = method ? method_getTypeEncoding(method) : NULL;
	if (!types || types[0] != '^' || method_getNumberOfArguments(method) != 2) return nil;
	uintptr_t song = (uintptr_t)((void *(*)(id, SEL))objc_msgSend)(document, selector);
	uint32_t signature = 0;
	uint64_t sequence = 0;
	if (!SafeRead(song, &signature, sizeof signature) || (signature != 0xABC04723 && signature != 0xABC04713)) return nil;
	if (!SafeRead(song + 0xa30, &sequence, sizeof sequence)) return nil;
	const uintptr_t offsets[] = {0x228, 0x318};
	for (int t = 0; t < 2; t++) {
		uint64_t table[2] = {0};
		if (!SafeRead((uintptr_t)sequence + offsets[t], table, sizeof table)) return nil;
		if (table[1] < table[0] || (table[1] - table[0]) % 16 || table[1] - table[0] > 16 * 100000) return nil;
		// An undone command leaves the entries of its hidden tracks behind, leading nowhere (22.12 14:12).
		for (uintptr_t entry = (uintptr_t)table[0]; entry < (uintptr_t)table[1]; entry += 16) {
			uint64_t track = 0;
			struct { uint8_t bytes[8]; uint32_t number; } head;
			if (!SafeRead(entry, &track, sizeof track)) return nil;
			if (!SafeRead((uintptr_t)track, &head, sizeof head) || !(head.bytes[2] & 1)) continue;	// bit 0: a track, by Logic's own check
			[owned addIndex:head.number];
			if (t == 0) (*tracks)++;
		}
	}
	return owned;
}

static NSDictionary *Model(void) {	// the main thread; nil when it is not there, not whole, or not as it is known
	if (NSApp.modalWindow) return nil;	// while Logic asks, it keeps the lists twice (22.12 13:50)
	uintptr_t slot = RegistrySlot();
	uint64_t registry = 0, range[2] = {0};
	if (!slot || !SafeRead(slot, &registry, sizeof registry) || !SafeRead((uintptr_t)registry, range, sizeof range)) return nil;
	if (range[1] <= range[0] || (range[1] - range[0]) % 8 || range[1] - range[0] > 8 * 100000) return nil;
	NSMutableData *entries = [NSMutableData dataWithLength:range[1] - range[0]];
	if (!SafeRead((uintptr_t)range[0], entries.mutableBytes, entries.length)) return nil;
	NSUInteger regions = 0, notes = 0, events = 0, tracks = 0;
	NSIndexSet *owned = OwnedLists(&tracks);
	if (!owned) return nil;
	uint64_t total = 0;
	NSMutableArray *digests = [NSMutableArray array];
	for (NSUInteger i = 0; i < entries.length / 8; i++) {
		uint64_t entry = ((const uint64_t *)entries.bytes)[i], span[2] = {0};
		if (!entry) continue;
		if (!SafeRead((uintptr_t)entry, span, sizeof span) || span[1] < span[0] || (span[1] - span[0]) % 16) return nil;
		if ((total += span[1] - span[0]) > kModelBytes) return nil;
		if (span[1] - span[0] < 16) continue;
		uint64_t first = 0;
		if (!SafeRead((uintptr_t)span[0], &first, sizeof first)) return nil;
		NSUInteger kind = first & 0xff;	// not owned: of the song when it is a global list (tempo, signature, markers), else the clipboard's
		if (![owned containsIndex:i] && !(kind >= 0x10 && kind <= 0x12) && kind != 0x30 && kind != 0x32) continue;
		NSMutableData *list = [NSMutableData dataWithLength:span[1] - span[0]];
		if (!SafeRead((uintptr_t)span[0], list.mutableBytes, list.length)) return nil;
		const uint64_t *unit = list.bytes, *end = unit + list.length / 8;
		uint64_t hash = 0;
		NSUInteger heads = 0;
		for (; unit < end; unit += 2) {
			if (unit[0] >> 63) {	// goes on with the event before it; an empty one says nothing, and an Undo leaves some behind (22.12 14:15)
				if ((unit[0] & 0x00ffffffffffffffu) || unit[1]) hash = Mix(Mix(hash, unit[0]), unit[1]);
				continue;
			}
			NSUInteger type = unit[0] & 0xff;
			if (type == 0xf1 || unit[0] >> 32 == 0x3fffffff) break;	// the end of the list, whatever is reserved behind it; some lists end in type 0 there (22.12 16:30)
			if (type == 0x20 || type == 0x24) regions++;
			else if (type >= 0x90 && type <= 0x9f) notes++;
			else events++;
			heads++;
			uint64_t marks = 1ull << 63;	// selected
			if (type == 0x20 || type == 0x24) marks |= 1ull << 40;	// a region that was moved once: stays after the Undo that puts it back
			hash = Mix(Mix(hash, unit[0]), unit[1] & ~marks);
		}
		if (heads) [digests addObject:@(hash)];
	}
	[digests sortUsingSelector:@selector(compare:)];
	uint64_t digest = digests.count;
	for (NSNumber *hash in digests) digest = Mix(digest, hash.unsignedLongLongValue);
	NSMutableDictionary *model = [@{ @"regions": @(regions), @"notes": @(notes), @"events": @(events),
		@"digest": [NSString stringWithFormat:@"%016llx", (unsigned long long)digest] } mutableCopy];
	model[@"tracks"] = @(tracks);
	return model;
}

// One reading of everything that tells what a command did, taken on the main thread:
//   model                   see above; null when it cannot be read
//   undo_label              Logic's own record of the top of its undo stack — pushed by Logic through setUndoLabel:,
//                           it does not depend on menu validation
//   menu_undo, menu_redo    the Edit menu's items after asking it to validate itself — what opening the menu would
//                           do, without opening it. Seen to lag a step behind (2026-12-22 02:04): a hint, not proof
//   transport               the transport buttons (14 is Play: 1 = playing)
static NSDictionary *Reading(void) {
	NSString *undo = @"(no Edit menu)", *redo = @"";
	for (NSMenuItem *item in NSApp.mainMenu.itemArray) {
		if (![item.title isEqualToString:@"Edit"] || !item.submenu) continue;	// Logic's interface is English here
		[item.submenu update];
		NSArray *items = item.submenu.itemArray;
		NSMenuItem *first = items.firstObject, *second = items.count > 1 ? items[1] : nil;
		undo = first ? [NSString stringWithFormat:@"%@%@", first.isEnabled ? @"" : @"(disabled) ", first.title] : undo;
		redo = second ? [NSString stringWithFormat:@"%@%@", second.isEnabled ? @"" : @"(disabled) ", second.title] : @"";
		break;
	}
	return @{ @"undo_label": RemoteUndoLabel(), @"menu_undo": undo, @"menu_redo": redo, @"transport": TransportState(),
		  @"modal": NSApp.modalWindow ? WindowDescription(NSApp.modalWindow) : @"", @"model": Model() ?: NSNull.null };
}

static NSString *JSONString(id object) {
	NSData *data = [NSJSONSerialization dataWithJSONObject:object options:0 error:NULL];
	return data ? [[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding] : @"{\"error\":\"not serializable\"}";
}

static id OnMainInDialogs(id (^work)(void), NSTimeInterval timeout);
static NSString *AsJSON(id answer);

static NSString *ReadOnMain(void) {	// one reading, as JSON
	return AsJSON(OnMainInDialogs(^{ return Reading(); }, kMainTimeout));
}

// ---- modal dialogs ---------------------------------------------------------------------------------
// A modal dialog keeps the dispatcher from returning: it runs its own loop inside the call (first seen 2026-12-22
// 02:31 — Split asked what to do with a note crossing the playhead, a dialog its name does not announce). The call
// does not wait for it: a command inside the dispatcher is looked at every kTick seconds from inside that loop, and
// when it is found waiting in a dialog the call returns at once with what the dialog says ("pending"). The sequence
// stays inside Logic; the caller answers with "answer" — a second call, the bridge takes clients concurrently — and
// "outcome" tells what the command then did. After a dialog the sequence stops: what was planned after the command
// was planned without the answer (an Undo after a cancelled Split would take back something else).
//
// The button is pressed the way Logic presses it for a Logic Remote: -[CLgAppManager performModalSessionButtonCell:],
// read from the binary on 2026-12-22 (performClick: on the main thread in NSModalPanelRunLoopMode, then an empty event
// at the start of the queue to wake the modal loop). Logic Remote reaches that method through a number stored by
// performModalSessionButton: and picked up by modalWindowIdle when the loop idles; the cell is the same object either
// way, and so nothing depends on Logic's alert dictionary. Work that must run while a dialog is up reaches the main
// thread as that method does it — a perform in NSModalPanelRunLoopMode — not through the main queue.
//
// What a dialog says is read from the window itself, as it comes: buttons are the NSButtons of its view, in view
// order; "default" and "cancel" are the ones AppKit marks as answering Enter and Escape. All of it on the main
// thread, in our own call, under @try.

static const NSTimeInterval kTick = 0.25;	// how often a command inside the dispatcher is looked at

static NSArray *DialogModes(void) { return @[NSModalPanelRunLoopMode, NSDefaultRunLoopMode]; }

// A true or false for JSON, the same type everywhere.
static NSNumber *Flag(BOOL value) { return @(value); }

static BOOL EncodingIs(const char *types, NSString *expected) {	// the same letters, offsets left out
	NSString *letters = types ? [[[NSString alloc] initWithUTF8String:types] stringByReplacingOccurrencesOfString:@"[0-9]+" withString:@"" options:NSRegularExpressionSearch range:NSMakeRange(0, strlen(types))] : nil;
	return [letters isEqualToString:expected];
}

@interface MainCall : NSObject
@property (copy) id (^work)(void);		// for the main thread; whatever it answers goes back to the caller
@property (strong) dispatch_semaphore_t done;
@property (strong) id answer;
@end

@implementation MainCall
- (void)run {
	@try { self.answer = self.work(); } @catch (NSException *exception) { self.answer = [NSString stringWithFormat:@"Logic raised %@: %@", exception.name, exception.reason]; }
	dispatch_semaphore_signal(self.done);
}
@end

// Work for the main thread that must also run while a modal dialog is up. nil when the main thread did not get to
// it in time; an NSString when Logic raised.
static id OnMainInDialogs(id (^work)(void), NSTimeInterval timeout) {
	MainCall *call = [MainCall new];
	call.work = work;
	call.done = dispatch_semaphore_create(0);
	[call performSelectorOnMainThread:@selector(run) withObject:nil waitUntilDone:NO modes:DialogModes()];
	if (dispatch_semaphore_wait(call.done, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(timeout * NSEC_PER_SEC)))) return nil;
	return call.answer;
}

// A main-thread answer as JSON: whatever came back, the text of an exception included.
static NSString *AsJSON(id answer) {
	if ([answer isKindOfClass:NSString.class]) return JSONString(@{ @"error": answer });
	return JSONString(answer ?: @{ @"error": @"the main thread did not get to it in time" });
}

static NSString *WindowDescription(NSWindow *window) {
	NSMutableArray *buttons = [NSMutableArray array];
	for (NSView *view in window.contentView.subviews)
		if ([view isKindOfClass:NSButton.class]) [buttons addObject:[(NSButton *)view title] ?: @""];
	return [NSString stringWithFormat:@"'%@' [%@] buttons: %@", window.title ?: @"", Name(window), [buttons componentsJoinedByString:@" | "]];
}

// What a dialog offers, as it comes: its text (labels that cannot be edited), its buttons (NSButtons in view order —
// a pop-up is not one of them) and its choices (the first radio group of more than one titled cell, as "Keep /
// Shorten / Split" in Logic's question about notes crossing a split point, seen 2026-12-22 07:57).
static NSArray *ChoiceCells(NSMatrix *matrix) {
	NSMutableArray *cells = [NSMutableArray array];
	[matrix.cells enumerateObjectsUsingBlock:^(NSCell *cell, NSUInteger index, BOOL *stop) {
		if (cell.title.length) [cells addObject:@{ @"index": @(index), @"title": cell.title, @"selected": Flag(cell.state == NSControlStateValueOn) }];
	}];
	return cells;
}

static void Collect(NSView *view, NSInteger depth, NSMutableArray *labels, NSMutableArray *buttons, NSMutableArray *choices) {
	if (!view || depth > 8) return;
	for (NSView *sub in view.subviews) {
		if (sub.hidden) continue;
		if ([sub isKindOfClass:NSMatrix.class]) { if (ChoiceCells((NSMatrix *)sub).count > 1) [choices addObject:sub]; }
		else if ([sub isKindOfClass:NSButton.class] && ![sub isKindOfClass:NSPopUpButton.class]) [buttons addObject:sub];	// what a button holds is its image and its title
		else if ([sub isKindOfClass:NSTextField.class] && ![(NSTextField *)sub isEditable]) {	// the text of the dialog
			NSString *text = [(NSTextField *)sub stringValue];
			if (text.length) [labels addObject:text];
		} else Collect(sub, depth + 1, labels, buttons, choices);
	}
}

static void Gather(NSWindow *window, NSMutableArray *labels, NSMutableArray *buttons, NSMutableArray *choices) {
	Collect(window.contentView, 0, labels, buttons, choices);
}

static NSArray *DialogButtons(NSWindow *window) {	// the same order every time: what an "index" refers to
	NSMutableArray *labels = [NSMutableArray array], *buttons = [NSMutableArray array], *choices = [NSMutableArray array];
	Gather(window, labels, buttons, choices);
	return buttons;
}

static NSString *ButtonTitle(NSButton *button) {
	if (button.title.length) return button.title;
	if (button.alternateTitle.length) return button.alternateTitle;
	return button.image ? @"(image)" : @"(no title)";
}

static NSString *ButtonRole(NSWindow *window, NSButton *button) {	// by AppKit's own marks of what Enter and Escape press
	if ((window.defaultButtonCell && window.defaultButtonCell == button.cell) || [button.keyEquivalent isEqualToString:@"\r"]) return @"default";
	if ([button.keyEquivalent isEqualToString:@"\x1b"]) return @"cancel";
	return @"other";
}

// Which showing of a modal dialog this is. The window does not tell: Logic asks the same question in the same window every
// time (2026-12-22 13:47: the token of a cancelled "Notes Crossing Split Point" fitted the next one, and an answer meant
// for the first went to the second). So showings are counted: a new one with every command that goes out, every button
// pressed from here, and whenever Logic itself says that a modal session begins or has ended — the user's own included.
// Counting one too many only means that the dialog has to be read again. Main thread only.
static NSUInteger gShowing;

static void WatchModalSessions(void) {	// from the first token on: before it there is nothing to outdate
	static dispatch_once_t once;
	dispatch_once(&once, ^{
		for (NSString *name in @[@"CLgWillBeginModalForWindowNotification", @"CLgEndedModalSessionNotification"])
			[NSNotificationCenter.defaultCenter addObserverForName:name object:nil queue:NSOperationQueue.mainQueue usingBlock:^(NSNotification *note) { (void)note; gShowing++; }];
	});
}

// An answer carries the token back, so a button is pressed only in the dialog the caller has read — not in the next one,
// or in one the user opened meanwhile. What is selected in the dialog is left out: the user may change that while the
// caller decides.
static NSString *DialogToken(NSWindow *window, NSArray *labels, NSArray *buttons, NSArray *choices) {
	WatchModalSessions();
	NSMutableArray *parts = [NSMutableArray arrayWithObjects:[@(gShowing) stringValue], [@(window.windowNumber) stringValue], window.title ?: @"", nil];
	[parts addObjectsFromArray:labels];
	for (NSButton *button in buttons) [parts addObject:[@"button " stringByAppendingString:ButtonTitle(button)]];
	for (NSDictionary *cell in choices.count ? ChoiceCells(choices.firstObject) : @[]) [parts addObject:[@"choice " stringByAppendingString:cell[@"title"]]];
	NSData *data = [[parts componentsJoinedByString:@"\x1f"] dataUsingEncoding:NSUTF8StringEncoding allowLossyConversion:YES];
	unsigned char digest[CC_SHA256_DIGEST_LENGTH];
	CC_SHA256(data.bytes, (CC_LONG)data.length, digest);
	NSMutableString *token = [NSMutableString string];
	for (int i = 0; i < 8; i++) [token appendFormat:@"%02x", digest[i]];
	return token;
}

static NSDictionary *DescriptionOf(NSWindow *window, NSArray *labels, NSArray *buttons, NSArray *choices) {
	NSMutableArray *described = [NSMutableArray array];
	[buttons enumerateObjectsUsingBlock:^(NSButton *button, NSUInteger index, BOOL *stop) {
		[described addObject:@{ @"index": @(index), @"title": ButtonTitle(button), @"role": ButtonRole(window, button) }];
	}];
	NSString *text = [labels componentsJoinedByString:@"\n"];
	if (text.length > 800) text = [[text substringToIndex:800] stringByAppendingString:@"…"];
	return @{ @"token": DialogToken(window, labels, buttons, choices), @"title": window.title ?: @"", @"class": Name(window), @"text": text, @"buttons": described,
		@"choices": choices.count ? ChoiceCells(choices.firstObject) : @[] };
}

static NSDictionary *DialogDescription(NSWindow *window) {
	NSMutableArray *labels = [NSMutableArray array], *buttons = [NSMutableArray array], *choices = [NSMutableArray array];
	Gather(window, labels, buttons, choices);
	return DescriptionOf(window, labels, buttons, choices);
}

// The way Logic presses a dialog button for a Logic Remote; where that method is not there in that shape, the same
// steps by hand. Only exact encodings are called.
static NSString *PressDialogButton(NSWindow *window, NSButton *button) {
	gShowing++;	// whatever is up after this is not what was read before it
	SEL manager = Selector(@"unilibAppManager"), press = Selector(@"performModalSessionButtonCell:");
	Method method = NSApp ? class_getInstanceMethod([NSApp class], manager) : NULL;
	const char *types = method ? method_getTypeEncoding(method) : NULL;
	NSString *how = nil;
	if (EncodingIs(types, @"@@:")) {
		id target = ((id (*)(id, SEL))objc_msgSend)(NSApp, manager);
		method = [target respondsToSelector:press] ? class_getInstanceMethod([target class], press) : NULL;
		types = method ? method_getTypeEncoding(method) : NULL;
		if (EncodingIs(types, @"v@:@")) {
			((void (*)(id, SEL, id))objc_msgSend)(target, press, button.cell);
			how = [NSString stringWithFormat:@"-[%s performModalSessionButtonCell:]", class_getName([target class])];
		}
	}
	if (!how) {
		[button.cell performSelectorOnMainThread:@selector(performClick:) withObject:nil waitUntilDone:YES modes:@[NSModalPanelRunLoopMode]];
		[NSApp postEvent:[NSEvent otherEventWithType:13 location:NSZeroPoint modifierFlags:0 timestamp:0 windowNumber:0 context:nil subtype:6 data1:0 data2:0] atStart:YES];	// an empty event, as Logic posts it
		how = @"performClick: in the modal loop — the steps Logic's performModalSessionButtonCell: takes, which is not here in that shape";
	}
	return how;
}

static NSMutableArray *gRecords, *gNumbers;	// main thread only
static NSMutableDictionary *gDialogs;			// per slot: what the dialog said — main thread only
static NSDictionary *gLast;
static NSString *gEarly, *gOutcome, *gPressed;
static NSDictionary *gAnswered;
static NSUInteger gIndex, gGeneration;
static NSTimeInterval gGap;
static BOOL gActive, gAutoCancel, gEarlySent;
static dispatch_semaphore_t gDone;

// Presses the dialog's Cancel (its Escape button, else a button titled Cancel); nil when there is none.
static NSString *PressCancel(NSWindow *window) {
	NSDictionary *description = DialogDescription(window);
	NSUInteger index = NSNotFound;
	for (NSDictionary *button in description[@"buttons"])
		if ([button[@"role"] isEqualToString:@"cancel"]) { index = [button[@"index"] unsignedIntegerValue]; break; }
	if (index == NSNotFound)
		for (NSDictionary *button in description[@"buttons"])
			if ([button[@"title"] caseInsensitiveCompare:@"cancel"] == NSOrderedSame) { index = [button[@"index"] unsignedIntegerValue]; break; }
	NSArray *buttons = DialogButtons(window);
	return index < buttons.count ? PressDialogButton(window, buttons[index]) : nil;
}

// Looks at one command of the running sequence while it is inside the dispatcher. Scheduled with a perform in the
// modal mode, so it runs inside the dialog's own loop; it reschedules itself until the command has returned.
@interface DialogWatch : NSObject
@property (assign) NSUInteger generation, slot;
@end

@implementation DialogWatch
- (void)tick {
	if (!gActive || self.generation != gGeneration || self.slot != gIndex || self.slot < gRecords.count) return;	// over, one way or another
	NSWindow *modal = NSApp.modalWindow;
	if (!modal) {	// still inside the dispatcher, no dialog to be seen yet
		[self performSelector:@selector(tick) withObject:nil afterDelay:kTick inModes:DialogModes()];
		return;
	}
	gDialogs[@(self.slot)] = DialogDescription(modal);
	if (gAutoCancel) gPressed = PressCancel(modal);
	if (gPressed || gEarlySent) return;	// answered on the spot, or already handed over
	gEarlySent = YES;	// the command is waiting in a dialog: hand it over at once
	gEarly = JSONString(@{ @"pending": Flag(YES), @"command": gNumbers[self.slot], @"dialog": gDialogs[@(self.slot)], @"commands": gRecords ?: @[] });
	dispatch_semaphore_signal(gDone);
}
@end

static void Finish(NSString *error, NSString *stopped) {	// the sequence is over; "stopped" when a dialog cut it short
	gActive = NO;
	NSMutableDictionary *out = [NSMutableDictionary dictionary];
	if (error) out[@"error"] = error;
	if (stopped) out[@"stopped"] = stopped;
	out[@"commands"] = gRecords ?: @[];
	if (!error && !stopped) out[@"transport"] = gLast[@"transport"] ?: @"";
	gOutcome = JSONString(out);
	dispatch_semaphore_signal(gDone);
}

// Several key commands in a row, each one only after the previous had a moment to land — so that an action and
// its Undo are not separated by anything else the user or another tool may do in between. The main thread is
// never held between the commands: they are scheduled one after another with "gap" seconds in between.
//
// What comes back is JSON: { "commands": [ { "number", "rc", "model_before", "model_after", "undo_before", "undo_after", "menu_undo_before",
// "menu_undo_after", "menu_redo_before", "menu_redo_after", "dialog", "pressed" }, ... ], "transport" } — the
// same with "error"; the same with "stopped" when a dialog cut the sequence short (then "dialog" says which, and
// "pressed" how it was answered); or, while a command waits inside a dialog, at once: { "pending": true,
// ("kept_back" counts how often Logic wanted to come to the front during the command and was kept where it was.)
// "command", "dialog": { "token", "title", "text", "buttons": [ { "index", "title", "role" } ] }, "commands" }.
//
// "rc" is the dispatcher's own answer, bit 0: set means the command was executed; clear means Logic refused it —
// and beeps, and shows "Command not available because the focused view does not support this command" (read from
// the dispatcher on 2026-12-22: the BOOL of its executor goes straight back to the caller; on refusal the value is
// a leftover register, anything but 1). A refusal is free of side effects other than that beep and note; an
// execution is confirmed by "undo_after" naming the action.
// Logic brings itself in front of whatever the user is doing to ask its question: -[SmallDialogController show] calls
// activateIgnoringOtherApps: first (measured 2026-12-22 13:55: 0.03 s after a Split went out). A question that a command
// from here raises is answered from here, so for as long as the command is inside the dispatcher that call does nothing;
// then the method is Logic's again. A click on Logic still brings it forward, the question included.
static NSUInteger gKeptBack;

static void KeepBack(id self, SEL _cmd, BOOL flag) { (void)self; (void)_cmd; if (flag) gKeptBack++; }	// AppKit calls it with NO for every modal window: that takes no focus

static int Dispatch(int (*dispatcher)(int, int, int, int), int number) {
	Method method = NSApp ? class_getInstanceMethod([NSApp class], @selector(activateIgnoringOtherApps:)) : NULL;
	const char *types = method ? method_getTypeEncoding(method) : NULL;
	IMP own = EncodingIs(types, @"v@:B") || EncodingIs(types, @"v@:c") ? method_setImplementation(method, (IMP)KeepBack) : NULL;
	@try {
		return dispatcher(number, 0, 2, 0);	// the very call Logic's own "/transport/pauseplay" handler makes; does not return while a modal dialog is up
	} @finally {
		if (own) method_setImplementation(method, own);
	}
}

static void Step(void) {	// one command of the sequence, on the main thread
	@try {
		gLast = Reading();
		if (gIndex > 0) {	// how the previous command left things
			NSMutableDictionary *record = gRecords[gIndex - 1];
			record[@"model_after"] = gLast[@"model"];
			record[@"undo_after"] = gLast[@"undo_label"];
			record[@"menu_undo_after"] = gLast[@"menu_undo"];
			record[@"menu_redo_after"] = gLast[@"menu_redo"];
			if (gDialogs[@(gIndex - 1)]) record[@"dialog"] = gDialogs[@(gIndex - 1)];
			if (gPressed) { record[@"pressed"] = gPressed; gPressed = nil; }
			if (gAnswered) { record[@"answered"] = gAnswered; gAnswered = nil; }
		}
		if (gIndex == gNumbers.count) { Finish(nil, nil); return; }
		if (gDialogs[@(gIndex - 1)]) {	// the command before raised a dialog: what follows was planned without its answer
			NSUInteger left = gNumbers.count - gIndex;
			Finish(nil, [NSString stringWithFormat:@"command %ld raised a dialog; the %@ that followed (%@) %@ not sent, they were planned without its answer",
				(long)[gNumbers[gIndex - 1] intValue], left == 1 ? @"command" : @"commands", [[gNumbers subarrayWithRange:NSMakeRange(gIndex, left)] componentsJoinedByString:@", "], left == 1 ? @"was" : @"were"]);
			return;
		}
	} @catch (NSException *exception) {
		Finish([NSString stringWithFormat:@"Logic raised %@: %@", exception.name, exception.reason], nil);
		return;
	}
	if (NSApp.modalWindow) {	// nothing goes into Logic while it is asking the user something
		Finish([NSString stringWithFormat:@"a modal dialog is open, nothing was sent: %@", WindowDescription(NSApp.modalWindow)], nil);
		return;
	}
	int (*dispatcher)(int, int, int, int) = (int (*)(int, int, int, int))Dispatcher();
	if (!dispatcher) {
		Finish(@"Logic's key command dispatcher is not where this build keeps it", nil);
		return;
	}
	DialogWatch *watch = [DialogWatch new];	// looks at this command while it is inside the dispatcher
	watch.generation = gGeneration;
	watch.slot = gIndex;
	[watch performSelector:@selector(tick) withObject:nil afterDelay:kTick inModes:DialogModes()];
	gShowing++;
	NSUInteger kept = gKeptBack;
	int rc = Dispatch(dispatcher, [gNumbers[gIndex] intValue]);
	[gRecords addObject:[NSMutableDictionary dictionaryWithDictionary:@{ @"number": gNumbers[gIndex], @"rc": @(rc), @"kept_back": @(gKeptBack - kept),
		@"model_before": gLast[@"model"], @"undo_before": gLast[@"undo_label"], @"menu_undo_before": gLast[@"menu_undo"], @"menu_redo_before": gLast[@"menu_redo"] }]];
	gIndex++;
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(gGap * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{ Step(); });
}

static NSString *DispatchSequence(NSArray<NSNumber *> *numbers, NSTimeInterval gap, BOOL autoCancel) {
	if (gActive) {	// still running — most likely waiting inside a dialog
		NSDictionary *pending = OnMainInDialogs(^{ return @{ @"command": gIndex < gNumbers.count ? gNumbers[gIndex] : NSNull.null, @"dialog": gDialogs[@(gIndex)] ?: NSNull.null }; }, 2.0);
		return JSONString(@{ @"error": @"an earlier sequence is still running, most likely waiting inside a dialog: answer it (answer) or read what became of it (outcome)",
			@"pending": @YES, @"command": pending ? pending[@"command"] ?: NSNull.null : NSNull.null, @"dialog": pending ? pending[@"dialog"] ?: NSNull.null : NSNull.null });
	}
	gRecords = [NSMutableArray array];
	gDialogs = [NSMutableDictionary dictionary];
	gNumbers = [numbers copy];
	gLast = @{};
	gIndex = 0;
	gGeneration++;
	gEarly = gOutcome = gPressed = nil;
	gAnswered = nil;
	gEarlySent = NO;
	gGap = gap;
	gAutoCancel = autoCancel;
	gDone = dispatch_semaphore_create(0);
	gActive = YES;
	dispatch_async(dispatch_get_main_queue(), ^{ Step(); });
	NSTimeInterval budget = numbers.count * (gap + 6.0) + kMainTimeout;
	if (dispatch_semaphore_wait(gDone, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(budget * NSEC_PER_SEC)))) {	// neither over nor a dialog seen
		NSDictionary *snapshot = OnMainInDialogs(^{ return @{ @"commands": gRecords ?: @[] }; }, 1.0);
		return JSONString(@{ @"error": @"the main thread did not get to it in time: a command is still inside the dispatcher, most likely a dialog Logic did not run as a modal window",
			@"pending": @YES, @"commands": snapshot ? snapshot[@"commands"] : @[] });
	}
	return gEarlySent ? gEarly : gOutcome;
}

static id Parsed(NSString *json) {
	return json ? [NSJSONSerialization JSONObjectWithData:[json dataUsingEncoding:NSUTF8StringEncoding] options:0 error:NULL] : nil;
}

static id SequenceState(void) {	// for a bridge thread: a snapshot taken on the main thread
	return OnMainInDialogs(^{
		NSWindow *modal = NSApp.modalWindow;
		return @{ @"active": Flag(gActive), @"outcome": gOutcome ?: NSNull.null, @"dialog_open": Flag(modal != nil),
			@"command": gActive && gIndex < gNumbers.count ? gNumbers[gIndex] : NSNull.null,
			@"dialog": modal ? DialogDescription(modal) : NSNull.null };
	}, 2.0);
}

// "answer <default|cancel|<index>> token=<token> [choice=<index|title>] [wait]": press that button of the dialog that is
// open now, if it is the one the token names — looked at and pressed in one go on the main thread, so nothing can come in
// between — the way Logic presses it for a Logic Remote, after picking one of its choices, if it offers any and one is
// asked for; and, when a sequence is waiting behind the dialog, wait for what it went on to do.
static NSString *Answer(NSString *what, NSString *token, NSString *choice, NSTimeInterval wait) {
	BOOL role = [what isEqualToString:@"default"] || [what isEqualToString:@"cancel"];
	if (!role && ![what isEqualToString:[@([what integerValue]) stringValue]]) return JSONString(@{ @"error": @"answer takes default, cancel or the index of a button of the dialog" });
	if (!token.length) return JSONString(@{ @"error": @"answer needs token=<token>, as \"dialog\" gives it: nothing was pressed" });
	__block BOOL followed = NO;
	NSDictionary *press = OnMainInDialogs(^{
		NSWindow *modal = NSApp.modalWindow;
		if (!modal) return @{ @"error": @"no modal dialog is open" };
		NSMutableArray *labels = [NSMutableArray array], *buttons = [NSMutableArray array], *choices = [NSMutableArray array];
		Gather(modal, labels, buttons, choices);
		NSDictionary *description = DescriptionOf(modal, labels, buttons, choices);
		if (![description[@"token"] isEqualToString:token]) return @{ @"error": @"another dialog is open than the one that was read: nothing was pressed", @"dialog": description };
		NSUInteger index = NSNotFound;
		if (role) {
			for (NSDictionary *button in description[@"buttons"])
				if ([button[@"role"] isEqualToString:what]) { index = [button[@"index"] unsignedIntegerValue]; break; }
		} else index = [what integerValue];
		if (index == NSNotFound || index >= buttons.count) return @{ @"error": [NSString stringWithFormat:@"the open dialog has no button '%@'", what], @"dialog": description };
		NSMutableDictionary *result = [NSMutableDictionary dictionary];
		if (choice) {	// pick a radio cell: as a click would leave it — chosen, the others cleared
			if (!choices.count) return @{ @"error": @"the open dialog offers no choice", @"dialog": description };
			NSMatrix *matrix = choices.firstObject;
			NSArray *cells = ChoiceCells(matrix);
			NSUInteger pick = NSNotFound;
			for (NSDictionary *cell in cells)
				if (([choice isEqualToString:[@([choice integerValue]) stringValue]] && [cell[@"index"] unsignedIntegerValue] == [choice integerValue]) || [cell[@"title"] caseInsensitiveCompare:choice] == NSOrderedSame) { pick = [cell[@"index"] unsignedIntegerValue]; break; }
			if (pick == NSNotFound) return @{ @"error": [NSString stringWithFormat:@"the open dialog offers no choice '%@'", choice], @"dialog": description };
			[matrix selectCellAtRow:pick / MAX((NSInteger)1, (NSInteger)matrix.numberOfColumns) column:pick % MAX((NSInteger)1, (NSInteger)matrix.numberOfColumns)];	// cells are listed row by row
			[matrix.cells enumerateObjectsUsingBlock:^(NSCell *cell, NSUInteger i, BOOL *stop) { [cell setState:(NSControlStateValue)(i == pick ? NSControlStateValueOn : NSControlStateValueOff)]; }];
			result[@"choice"] = @{ @"index": @(pick), @"title": [matrix.cells[pick] title] ?: @"" };
			result[@"choices"] = ChoiceCells(matrix);
		}
		followed = gActive;	// a sequence is waiting behind this dialog
		result[@"pressed"] = PressDialogButton(modal, buttons[index]);
		result[@"button"] = description[@"buttons"][index];
		NSMutableDictionary *answered = [result[@"button"] mutableCopy];	// Step puts this into the record of the command that raised the dialog
		answered[@"pressed"] = result[@"pressed"];
		if (result[@"choice"]) answered[@"choice"] = result[@"choice"];
		gAnswered = answered;
		return (NSDictionary *)[result copy];
	}, 3.0);
	if (!press) return JSONString(@{ @"error": @"the main thread did not get to it in time: nothing was pressed" });
	NSMutableDictionary *out = [press isKindOfClass:NSDictionary.class] ? [press mutableCopy] : [NSMutableDictionary dictionaryWithDictionary:@{ @"error": press }];
	if (out[@"error"]) return JSONString(out);
	for (NSTimeInterval left = wait + kTick;; left -= kTick) {	// what did the command go on to do
		NSDictionary *state = SequenceState();
		if (![state isKindOfClass:NSDictionary.class]) { out[@"error"] = @"the button was pressed, but the main thread did not say what followed"; break; }
		BOOL active = [state[@"active"] boolValue], open = [state[@"dialog_open"] boolValue];
		if (!active || (!followed && !open) || left <= 0) {
			out[@"dialog_open"] = Flag(open);
			out[@"pending"] = Flag(active && followed);
			if (open && ![state[@"dialog"] isEqual:NSNull.null]) out[@"dialog"] = state[@"dialog"];	// the next question, with its own token
			if (followed) out[@"outcome"] = [state[@"outcome"] isEqual:NSNull.null] ? NSNull.null : Parsed(state[@"outcome"]) ?: @{ @"error": @"not serializable" };
			break;
		}
		usleep((useconds_t)(kTick * 1000000));
	}
	return JSONString(out);
}

// "outcome [wait]": what became of the last sequence — over, cut short by a dialog, or still waiting in one.
static NSString *Outcome(NSTimeInterval wait) {
	for (NSTimeInterval left = wait + kTick;; left -= kTick) {
		id state = SequenceState();
		if (![state isKindOfClass:NSDictionary.class]) return AsJSON(state);
		BOOL active = [state[@"active"] boolValue];
		if (!active || left <= 0) {
			NSMutableDictionary *out = [state mutableCopy];
			[out removeObjectForKey:@"active"];
			out[@"pending"] = Flag(active);
			out[@"outcome"] = [state[@"outcome"] isEqual:NSNull.null] ? NSNull.null : Parsed(state[@"outcome"]) ?: @{ @"error": @"not serializable" };
			if (!active && [out[@"outcome"] isEqual:NSNull.null]) out[@"error"] = @"no sequence has run in this Logic yet";
			return JSONString(out);
		}
		usleep((useconds_t)(kTick * 1000000));
	}
}

static NSString *DialogNow(void) {	// "dialog": the modal dialog that is open now
	return AsJSON(OnMainInDialogs(^{ NSWindow *modal = NSApp.modalWindow; return modal ? DialogDescription(modal) : @{ @"none": @YES }; }, 3.0));
}

static NSString *Describe(id router, id controller) {
	NSDictionary *routings = Get(router, @"routings");
	NSMutableString *s = [NSMutableString string];
	[s appendFormat:@"router %@: connected=%d canUseJSON=%d hostType=%ld connected=%lu found=%lu available=%lu\n", Name(router), GetBool(router, @"isConnected"), GetBool(router, @"canUseJSON"), (long)GetInteger(router, @"hostType"), Count(Get(router, @"connectedMAPeers")), Count(Get(router, @"foundPeers")), Count(Get(router, @"availablePeers"))];
	[s appendFormat:@"routings: %lu pattern(s)\n", (unsigned long)routings.count];
	for (NSString *pattern in [routings.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
		[s appendFormat:@"  %-36s -> %@\n", [pattern isKindOfClass:NSString.class] ? [pattern UTF8String] : "(not a string)", Shape(routings[pattern])];
		for (id responder in Responders(routings[pattern])) [s appendFormat:@"      %@  patterns %@\n", Name(responder), Shorten(Patterns(responder))];
	}
	[s appendFormat:@"controller (only if a remote is connected): %@\n", Name(controller)];
	for (id responder in Get(controller, @"messageResponders")) [s appendFormat:@"  responder %@  patterns %@\n", Name(responder), Shorten(Patterns(responder))];
	return s;
}

// One Logic Remote message, delivered the way the router delivers it. Runs on the main thread.
static void Deliver(id router, NSString *address, id value, NSMutableString *report) {
	NSMutableDictionary *targets = [NSMutableDictionary dictionary];	// by pattern, the way the router sees them
	NSDictionary *routings = Get(router, @"routings");
	for (NSString *pattern in routings) {
		if (![pattern isKindOfClass:NSString.class] || ![address hasPrefix:pattern]) continue;
		NSMutableArray *able = [NSMutableArray array];
		for (id responder in Responders(routings[pattern]))
			if ([responder respondsToSelector:Selector(@"messageReceivedAtAddress:withArgument:fromPeer:")] || [responder respondsToSelector:Selector(@"messageReceivedAtAddress:withArgument:")]) [able addObject:responder];
		if (able.count) targets[pattern] = able;
	}
	if (!targets.count) {
		[report appendFormat:@"nothing is registered for this address (the controller was not created in this process)\n"];
		return;
	}
	id peer = SyntheticPeer();
	for (NSString *pattern in [targets.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
		NSMutableArray *delivered = [NSMutableArray array];
		for (id responder in targets[pattern]) {
			if ([responder respondsToSelector:Selector(@"isActive")] && !GetBool(responder, @"isActive")) continue;
			BOOL threeArguments = [responder respondsToSelector:Selector(@"messageReceivedAtAddress:withArgument:fromPeer:")];
			SEL selector = Selector(threeArguments ? @"messageReceivedAtAddress:withArgument:fromPeer:" : @"messageReceivedAtAddress:withArgument:");
			((void (*)(id, SEL, id, id, id))objc_msgSend)(responder, selector, address, value, peer);
			[delivered addObject:threeArguments ? Name(responder) : [Name(responder) stringByAppendingString:@" (two-argument form)"]];
		}
		[report appendFormat:@"%@: %@\n", pattern, delivered.count ? [delivered componentsJoinedByString:@", "] : @"(no active responder)"];
	}
}

// Logic's load address. Not through dyld's image 0: a library inserted at launch (this bridge) comes first there.
static uintptr_t LogicSlide(void) {
	Method method = class_getInstanceMethod(NSClassFromString(@"LgLogicRemoteController"), Selector(@"shouldConnectToPeerID:ofType:"));
	Dl_info info;
	if (!method || !dladdr((const void *)method_getImplementation(method), &info) || !info.dli_fbase) return 0;
	return (uintptr_t)info.dli_fbase - 0x100000000u;
}

// Only for the gate's host, which has no Logic dispatcher: outside Logic, and only when FTMI_PROBE_DISPATCHER names
// a function, that one stands in (minihost.m, --dialogs). Logic ignores the variable.
static void *HostDispatcher(void) { return HostSymbol("FTMI_PROBE_DISPATCHER"); }

static void *HostSymbol(const char *variable) {	// FTMI_PROBE_REGISTRY likewise: the host's own event lists
	if ([[[NSBundle mainBundle] bundleIdentifier] hasPrefix:@"com.apple.logic"]) return NULL;
	const char *symbol = getenv(variable);
	if (!symbol || !*symbol) return NULL;
	void *hook = dlsym(RTLD_DEFAULT, symbol);
	return hook && hook != (void *)-1 ? hook : NULL;
}

static void *Dispatcher(void) {
	static void *hook = NULL;
	static BOOL looked = NO;
	if (!looked) { looked = YES; hook = HostDispatcher(); }
	if (hook) return hook;
	uint32_t words[sizeof kDispatcherSignature / sizeof *kDispatcherSignature] = {0};
	uintptr_t address = kDispatcherAddress + LogicSlide();
	if (!SafeRead(address, words, sizeof words) || memcmp(words, kDispatcherSignature, sizeof words)) return NULL;
	return (void *)address;
}

// Why the dispatcher was or was not recognised: for the day the signature stops matching.
static NSString *Where(void) {
	uint32_t words[sizeof kDispatcherSignature / sizeof *kDispatcherSignature] = {0};
	uintptr_t slide = LogicSlide();	// what Dispatcher() uses; image 0 is the inserted bridge, not Logic
	uintptr_t address = kDispatcherAddress + slide;
	Boolean readable = SafeRead(address, words, sizeof words);
	Dl_info info;
	dladdr((const void *)address, &info);
	Method method = class_getInstanceMethod(NSClassFromString(@"LgLogicRemoteController"), Selector(@"shouldConnectToPeerID:ofType:"));
	Dl_info known;
	BOOL haveKnown = method && dladdr((const void *)method_getImplementation(method), &known);
	return [NSString stringWithFormat:@"image 0: header %p, name %s\nslide %#lx, address %#lx: readable %d, words %#010x %#010x (expected %#010x %#010x), all %lu match: %d\nvia a Logic method: base %p, slide %#lx\ndialog showings counted: %lu\nmodel: %@\n",
		_dyld_get_image_header(0), _dyld_get_image_name(0), (unsigned long)slide, (unsigned long)address, readable, words[0], words[1], kDispatcherSignature[0], kDispatcherSignature[1],
		(unsigned long)(sizeof kDispatcherSignature / sizeof *kDispatcherSignature), readable && !memcmp(words, kDispatcherSignature, sizeof words),
		haveKnown ? known.dli_fbase : NULL, haveKnown ? (unsigned long)((uintptr_t)known.dli_fbase - 0x100000000u) : 0ul, (unsigned long)gShowing, OnMainInDialogs(^{ return JSONString(Model() ?: @{}); }, kMainTimeout) ?: @"(main thread busy)"];
}

static NSString *Run(id router, id controller, NSArray *parts) {
	NSString *mode = parts[0];
	if ([mode isEqualToString:@"where"]) return Where();
	if ([mode isEqualToString:@"dry"]) return Describe(router, controller);
	if ([mode isEqualToString:@"state"]) {
		return OnMain(^(NSMutableString *report) { [report appendFormat:@"transport: %@\n", TransportState()]; });
	}
	if ([mode isEqualToString:@"send"] && parts.count > 1) {
		NSString *address = parts[1];
		NSString *json = parts.count > 2 ? [[parts subarrayWithRange:NSMakeRange(2, parts.count - 2)] componentsJoinedByString:@" "] : @"0";
		id value = [NSJSONSerialization JSONObjectWithData:[json dataUsingEncoding:NSUTF8StringEncoding] options:0 error:NULL] ?: json;	// a bare word: a string argument
		return OnMain(^(NSMutableString *report) {
			[report appendFormat:@"%@ %@ -> ", address, Shorten(value)];
			Deliver(router, address, value, report);
		});
	}
	if ([mode isEqualToString:@"undo"]) return ReadOnMain();
	if ([mode isEqualToString:@"dialog"]) return DialogNow();
	if ([mode isEqualToString:@"outcome"]) return Outcome(parts.count > 1 ? MAX(0.0, MIN(30.0, [parts[1] doubleValue])) : 0.0);
	if ([mode isEqualToString:@"answer"] && parts.count > 1) {	// "answer <button> token=<token> [choice=<index|title>] [wait]"
		NSString *choice = nil, *token = nil;
		NSTimeInterval wait = 6.0;
		for (NSString *part in [parts subarrayWithRange:NSMakeRange(2, parts.count - 2)])
			if ([part hasPrefix:@"token="]) token = [part substringFromIndex:6];
			else if ([part hasPrefix:@"choice="]) choice = [part substringFromIndex:7];
			else wait = MAX(0.0, MIN(30.0, [part doubleValue]));
		return Answer(parts[1], token, choice.length ? choice : nil, wait);
	}
	if (([mode isEqualToString:@"key"] || [mode isEqualToString:@"keyseq"]) && parts.count > 1) {
		// Logic's own command numbers; the table is remote/data/logic-10.6.2-key-commands.tsv. "key N" is "keyseq N".
		NSTimeInterval gap = 1.2;	// seconds between one command and the reading that follows it
		if (parts.count > 2) gap = MAX(0.4, MIN(5.0, [parts[2] doubleValue]));
		BOOL autoCancel = [parts containsObject:@"cancel"];	// "cancel": a dialog a command raises gets its Cancel button at once
	NSMutableArray *numbers = [NSMutableArray array];
		for (NSString *token in [parts[1] componentsSeparatedByString:@","]) {
			NSString *trimmed = [token stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceCharacterSet];
			if (!trimmed.length) continue;
			NSInteger value = [trimmed integerValue];
			if (value < 1 || value > 4000 || numbers.count >= 8) return JSONString(@{ @"error": [NSString stringWithFormat:@"%@ is not a command number (1…4000), or more than 8 in a sequence", trimmed] });
			[numbers addObject:@(value)];
		}
		if (!numbers.count) return JSONString(@{ @"error": @"no command number" });
		return DispatchSequence(numbers, gap, autoCancel);
	}
	return [NSString stringWithFormat:@"unknown mode %@ (dry, state, undo, where, send <address> <json>, key <number>, keyseq <n,n,…> [gap] [cancel], dialog, answer <default|cancel|<index>> token=<token> [choice=<index|title>] [wait], outcome [wait])\n", mode];
}

int ftmi_bridge_init(char *out, size_t outSize, const char *argument) {
	NSString *spec = [NSString stringWithUTF8String:argument] ?: @"";
	NSArray *parts = [spec componentsSeparatedByString:@" "];
	NSMutableString *s = [NSMutableString string];
	@try {
		Class routerClass = NSClassFromString(@"MAPeerRouter");
		Class controllerClass = NSClassFromString(@"LgLogicRemoteController");
		if (!routerClass || !controllerClass) {
			strlcpy(out, "MAPeerRouter/LgLogicRemoteController are not loaded in this process", outSize);
			return 0;	// a plain test host
		}
		id router = ((id (*)(id, SEL))objc_msgSend)(routerClass, Selector(@"sharedRouter"));
		id controller = ((id (*)(id, SEL))objc_msgSend)(controllerClass, Selector(@"sharedControllerIfConnected"));
		[s appendString:Run(router, controller, parts)];
	} @catch (NSException *exception) {
		[s appendFormat:@"probe stopped: %@: %@\n", exception.name, exception.reason];
	}
	strlcpy(out, s.UTF8String ?: "", outSize);
	return 0;
}
