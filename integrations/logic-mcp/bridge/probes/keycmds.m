// keycmds: Logic's own key command table, as the Logic Remote controller reports it — without a remote.
//
//   argument: "<0|1>|<limit>|<out path>"
//     0|1      -[LgLogicRemoteController keyCommands:]'s argument. Checked live on 2026-12-22 01:45 and 01:49:
//               1 answers every command (1893), 0 answers 1838 — the same without the 55 marked "(Not to be
//               localized)". It does not tell whether a command can be run now: 2259 is in both lists and the
//               dispatcher refused it a few minutes later (the focused view did not support it)
//     limit    pairs printed in the reply (default 20, at most 60); the word "numbers" instead prints only the
//              command numbers, comma-separated — the set to check a command against before dispatching it
//     path     when given, every pair is also written there as "number <tab> group <tab> name" — only by Logic
//              itself; the gate's test host answers with its doubles and leaves the file alone
//
// What the getter does, read from the binary on 2026-12-22: it walks Logic's static table of command groups
// and builds an array of { "groupName": NSString, "bindingsArray": [ [NSNumber(short), NSString], ... ] },
// localizing the names through the main bundle and leaving out whatever "suppressedKeyCommands" holds. It
// sends nothing to peers and writes nothing into the table; its two helpers only initialize their C++
// function-local statics. So this probe dispatches nothing: it calls the getter once, on the main thread,
// under @try. Results: remote/data/logic-10.6.2-key-commands.tsv (all) and …-without-internal.tsv.
//
// Shapes are taken as they come: nothing is asked for a count unless it is an array, nothing is read as a
// string unless it is one. What does not fit is counted and described, not followed.

#import <Foundation/Foundation.h>
#import <dispatch/dispatch.h>
#import <objc/message.h>
#import <objc/runtime.h>
#import <string.h>

static const NSUInteger kDefaultLimit = 20, kMaxLimit = 60, kMaxPairs = 20000, kMaxLine = 200;

static NSString *Shape(id value) {
	return value ? [NSString stringWithFormat:@"%s", class_getName([value class])] : @"(nil)";
}

static NSString *Clip(NSString *text) {
	return text.length > kMaxLine ? [[text substringToIndex:kMaxLine] stringByAppendingString:@"…"] : text;
}

// "@16@0:8B16" — an object returned, self and _cmd, and one BOOL
static BOOL IsObjectWithOneBOOL(Method method) {
	const char *types = method ? method_getTypeEncoding(method) : NULL;
	if (!types || types[0] != '@') return NO;
	const char *p = types + 1;
	if (*p == '"') {
		const char *end = strchr(p + 1, '"');
		if (!end) return NO;
		p = end + 1;
	}
	while (*p >= '0' && *p <= '9') p++;
	if (*p++ != '@') return NO;
	while (*p >= '0' && *p <= '9') p++;
	if (*p++ != ':') return NO;
	while (*p >= '0' && *p <= '9') p++;
	if (*p++ != 'B') return NO;
	while (*p >= '0' && *p <= '9') p++;
	return *p == '\0';
}

int ftmi_bridge_init(char *out, size_t outSize, const char *argument) {
	NSString *spec = [NSString stringWithUTF8String:argument] ?: @"";
	NSArray *parts = [spec componentsSeparatedByString:@"|"];
	BOOL onlyAvailable = [parts[0] isEqualToString:@"1"];
	NSUInteger limit = parts.count > 1 && [parts[1] length] ? [parts[1] integerValue] : kDefaultLimit;
	if (limit < 1 || limit > kMaxLimit) limit = kDefaultLimit;
	NSString *path = parts.count > 2 && [parts[2] length] ? [[parts[2] stringByExpandingTildeInPath] copy] : nil;
	BOOL isLogic = [[[NSBundle mainBundle] bundleIdentifier] hasPrefix:@"com.apple.logic"];

	__block NSString *report = @"main thread did not answer in 5 s";
	dispatch_semaphore_t done = dispatch_semaphore_create(0);
	dispatch_async(dispatch_get_main_queue(), ^{
		@try {
			NSMutableString *s = [NSMutableString string];
			Class cls = NSClassFromString(@"LgLogicRemoteController");
			SEL list = NSSelectorFromString(@"keyCommands:"), shared = NSSelectorFromString(@"sharedController");
			Method method = cls ? class_getInstanceMethod(cls, list) : NULL;
			if (!cls || ![cls respondsToSelector:shared] || !IsObjectWithOneBOOL(method)) {
				report = [NSString stringWithFormat:@"refused: no +[LgLogicRemoteController sharedController] with -keyCommands:(BOOL) answering an object here (encoding %s)", method ? method_getTypeEncoding(method) : "-"];
				dispatch_semaphore_signal(done);
				return;
			}
			id controller = ((id (*)(id, SEL))objc_msgSend)(cls, shared);
			id result = controller ? ((id (*)(id, SEL, BOOL))objc_msgSend)(controller, list, onlyAvailable) : nil;
			if (![result isKindOfClass:NSArray.class]) {
				report = [NSString stringWithFormat:@"keyCommands:%d answered %@, not an array", onlyAvailable, Shape(result)];
				dispatch_semaphore_signal(done);
				return;
			}

			NSUInteger groups = 0, pairs = 0, odd = 0;
			NSMutableArray *file = [NSMutableArray array];	// "number \t group \t name", every pair that fits
			for (id group in result) {
				if (![group isKindOfClass:NSDictionary.class]) {
					if (++odd <= 5) [s appendFormat:@"odd element: %@\n", Shape(group)];
					continue;
				}
				groups++;
				id name = [group objectForKey:@"groupName"], bindings = [group objectForKey:@"bindingsArray"];
				NSString *groupName = [name isKindOfClass:NSString.class] ? name : [NSString stringWithFormat:@"<%@>", Shape(name)];
				if (![bindings isKindOfClass:NSArray.class]) {
					if (++odd <= 5) [s appendFormat:@"group %@: bindingsArray is %@\n", groupName, Shape(bindings)];
					continue;
				}
				for (id pair in bindings) {
					if (![pair isKindOfClass:NSArray.class] || ![pair count]) {
						if (++odd <= 5) [s appendFormat:@"group %@: a pair that is %@\n", groupName, Shape(pair)];
						continue;
					}
					id number = [pair objectAtIndex:0], text = [pair count] > 1 ? [pair objectAtIndex:1] : nil;
					if (![number isKindOfClass:NSNumber.class]) {
						if (++odd <= 5) [s appendFormat:@"group %@: a pair whose number is %@\n", groupName, Shape(number)];
						continue;
					}
					pairs++;
					if (file.count >= kMaxPairs) continue;
					NSString *commandName = [text isKindOfClass:NSString.class] ? text : [NSString stringWithFormat:@"<%@>", Shape(text)];
					[file addObject:[NSString stringWithFormat:@"%@\t%@\t%@", [number stringValue], groupName, commandName]];
				}
			}

			NSString *fileStatus = @"not requested";
			if (path) {
				if (!isLogic) fileStatus = @"not written: this is not Logic";
				else if (!pairs) fileStatus = @"not written: nothing came back";
				else {
					NSString *body = [NSString stringWithFormat:@"# Logic key commands as -[LgLogicRemoteController keyCommands:%d] reports them\n# number\tgroup\tname\n%@\n", onlyAvailable, [file componentsJoinedByString:@"\n"]];
					NSError *error = nil;
					BOOL written = [body writeToFile:path atomically:YES encoding:NSUTF8StringEncoding error:&error];
					fileStatus = written ? [NSString stringWithFormat:@"written: %@ (%lu lines)", path, (unsigned long)file.count] : [NSString stringWithFormat:@"NOT written: %@", error.localizedDescription];
				}
			}

			[s appendFormat:@"keyCommands:%d from %@: %lu groups, %lu pairs, %lu odd shapes; file %@\n", onlyAvailable, Shape(result), (unsigned long)groups, (unsigned long)pairs, (unsigned long)odd, fileStatus];
			if ([parts[1] isEqualToString:@"numbers"]) {	// just the numbers, comma-separated: what to check a command against before dispatching it
				NSMutableString *numbers = [NSMutableString string];
				for (NSString *line in file) [numbers appendFormat:@"%@%@", numbers.length ? @"," : @"", [[line componentsSeparatedByString:@"\t"] firstObject]];
				[s appendString:numbers];
				[s appendFormat:@"\n"];
				report = s;
				dispatch_semaphore_signal(done);
				return;
			}
			for (NSUInteger i = 0; i < file.count && i < limit; i++) [s appendFormat:@"%@\n", Clip(file[i])];
			if (file.count > limit) [s appendFormat:@"… %lu more\n", (unsigned long)(file.count - limit)];
			report = s;
		} @catch (NSException *exception) {
			report = [NSString stringWithFormat:@"exception: %@: %@", exception.name, exception.reason];
		}
		dispatch_semaphore_signal(done);
	});
	dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC));
	strlcpy(out, report.UTF8String ?: "", outSize);
	return 0;
}
