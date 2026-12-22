// FTMIBridge command server: the part shared by the AU shim and the DYLD shim.
// One thread per host process, one JSON command per connection, every connection served on its own thread (since
// 2026-12-22: a "load" that waits inside the host — a key command that raised a dialog — no longer keeps ping,
// info and the answer to that dialog waiting behind it). Every process listens on its own socket,
// /tmp/ftmi-bridge/<pid>.sock — Logic itself, and separately Apple's Audio Unit host if the component is on a
// track — so the bridges never steal each other's socket. Everything it does to the host is read-only unless a
// "load" command asks otherwise. What one command may do at a time is left to the callers: they serialise themselves.
//
//   {"cmd":"ping"}                      pid, bundle id, process name — no main-thread hop
//   {"cmd":"info"}                      app, windows, menu titles, responder chain, document (main thread)
//   {"cmd":"classes","pattern":"^Lg"}   class names matching a regex, sorted
//   {"cmd":"class","name":"LgPluginController"}   ivars, methods, properties, superclass chain
//   {"cmd":"load","path":"/x.dylib","arg":"..."}  dlopen + ftmi_bridge_init(char *out, size_t, const char *arg)

#import <Foundation/Foundation.h>
#import <AppKit/AppKit.h>
#import <objc/runtime.h>
#import <dlfcn.h>
#import <pthread.h>
#import <sys/socket.h>
#import <sys/un.h>
#import <sys/stat.h>
#import <errno.h>
#import "bridge_server.h"

static NSString * const kStateDir = @"/tmp/ftmi-bridge";
static const double kMainTimeout = 2.0;
static const NSUInteger kListCap = 500;

static NSString *SocketPath(void) {
	return [kStateDir stringByAppendingPathComponent:[NSString stringWithFormat:@"%d.sock", getpid()]];
}

static NSDictionary *Error(NSString *message) { return @{ @"error": message }; }

void FTMIBridgeServerNote(const char *what) {
	NSFileManager *fm = NSFileManager.defaultManager;
	[fm createDirectoryAtPath:kStateDir withIntermediateDirectories:YES attributes:@{NSFilePosixPermissions : @0700} error:NULL];
	NSString *path = [kStateDir stringByAppendingPathComponent:@"loaded.txt"];
	if (![fm fileExistsAtPath:path]) [fm createFileAtPath:path contents:[NSData data] attributes:nil];
	NSFileHandle *handle = [NSFileHandle fileHandleForWritingAtPath:path];
	if (!handle) return;
	NSString *line = [NSString stringWithFormat:@"%@ pid=%d %s\n", NSDate.date, getpid(), what];
	[handle seekToEndOfFile];
	[handle writeData:[line dataUsingEncoding:NSUTF8StringEncoding]];
	[handle closeFile];
}

// AppKit is main-thread-only: hop there and wait briefly; if the host is busy, say so instead of hanging.
static id OnMainThread(id (^block)(void)) {
	@try {
		if (NSThread.isMainThread) return block();
	} @catch (NSException *e) {
		return Error([NSString stringWithFormat:@"exception: %@", e.reason]);
	}
	__block id result = nil;
	dispatch_semaphore_t done = dispatch_semaphore_create(0);
	dispatch_async(dispatch_get_main_queue(), ^{
		@try { result = block(); } @catch (NSException *e) { result = Error([NSString stringWithFormat:@"exception: %@", e.reason]); }
		dispatch_semaphore_signal(done);
	});
	if (dispatch_semaphore_wait(done, dispatch_time(DISPATCH_TIME_NOW, (int64_t)(kMainTimeout * NSEC_PER_SEC))))
		return Error(@"main thread busy");
	return result ?: Error(@"no result");
}

static NSDictionary *DescribeWindow(NSWindow *window) {
	NSMutableDictionary *d = [NSMutableDictionary dictionary];
	d[@"class"] = NSStringFromClass(window.class);
	d[@"title"] = window.title ?: @"";
	d[@"visible"] = @(window.isVisible);
	d[@"key"] = @(window.isKeyWindow);
	d[@"controller"] = window.windowController ? NSStringFromClass(window.windowController.class) : @"";
	NSDocument *document = window.windowController.document;
	if (document) {
		d[@"document"] = @{
			@"class": NSStringFromClass(document.class),
			@"name": document.displayName ?: @"",
			@"path": document.fileURL.path ?: @"",
			@"edited": @(document.isDocumentEdited),
		};
	}
	NSMutableArray *chain = [NSMutableArray array];
	NSResponder *responder = window.firstResponder;
	for (int i = 0; responder && i < 12; i++, responder = responder.nextResponder)
		[chain addObject:NSStringFromClass(responder.class)];
	d[@"responders"] = chain;
	return d;
}

static NSDictionary *AppSnapshot(void) {	// main thread only
	NSMutableDictionary *out = [NSMutableDictionary dictionary];
	NSBundle *bundle = NSBundle.mainBundle;
	NSString *bundleID = bundle.bundleIdentifier ?: @"";
	out[@"pid"] = @(getpid());
	out[@"bundle_id"] = bundleID;
	out[@"main_bundle"] = bundle.bundlePath;
	out[@"process"] = NSProcessInfo.processInfo.processName;
	out[@"is_logic"] = @([bundleID isEqualToString:@"com.apple.logic10"]);
	out[@"version"] = bundle.infoDictionary[@"CFBundleShortVersionString"] ?: @"";
	NSApplication *app = NSApp;	// never sharedApplication: that would create an NSApplication in a host that has none
	out[@"app_class"] = app ? NSStringFromClass(app.class) : @"";
	NSMutableArray *windows = [NSMutableArray array];
	for (NSWindow *window in app.windows) [windows addObject:DescribeWindow(window)];
	out[@"windows"] = windows;
	NSMutableArray *menu = [NSMutableArray array];
	for (NSMenuItem *item in app.mainMenu.itemArray)
		if (item.title.length) [menu addObject:item.title];
	out[@"menu"] = menu;
	NSWindow *key = app.keyWindow ?: app.mainWindow;
	out[@"key_window"] = key ? NSStringFromClass(key.class) : @"";
	return out;
}

static NSDictionary *CmdClasses(NSDictionary *request) {
	NSString *pattern = request[@"pattern"] ?: @".*";
	NSUInteger limit = [request[@"limit"] unsignedIntegerValue] ?: 200;
	NSError *error = nil;
	NSRegularExpression *regex = [NSRegularExpression regularExpressionWithPattern:pattern options:NSRegularExpressionCaseInsensitive error:&error];
	if (!regex) return Error(error.localizedDescription);
	unsigned count = 0;
	Class *list = objc_copyClassList(&count);
	NSMutableArray *names = [NSMutableArray array];
	for (unsigned i = 0; i < count; i++) {
		NSString *name = NSStringFromClass(list[i]);
		if ([regex firstMatchInString:name options:0 range:NSMakeRange(0, name.length)]) [names addObject:name];
	}
	free(list);
	[names sortUsingSelector:@selector(compare:)];
	return @{ @"total": @(names.count), @"classes": [names subarrayWithRange:NSMakeRange(0, MIN(limit, names.count))] };
}

static NSArray *MethodList(Class cls, BOOL classMethods) {
	unsigned count = 0;
	Method *methods = class_copyMethodList(classMethods ? object_getClass(cls) : cls, &count);
	NSMutableArray *out = [NSMutableArray array];
	for (unsigned i = 0; i < count && i < kListCap; i++)
		[out addObject:@{ @"sel": NSStringFromSelector(method_getName(methods[i])), @"types": [NSString stringWithUTF8String:method_getTypeEncoding(methods[i])] ?: @"" }];
	free(methods);
	return out;
}

static NSDictionary *CmdClass(NSDictionary *request) {
	NSString *name = request[@"name"];
	Class cls = name ? NSClassFromString(name) : Nil;
	if (!cls) return Error([NSString stringWithFormat:@"no class named %@", name]);
	NSMutableArray *supers = [NSMutableArray array];
	for (Class c = class_getSuperclass(cls); c && supers.count < 16; c = class_getSuperclass(c)) [supers addObject:NSStringFromClass(c)];

	unsigned count = 0;
	NSMutableArray *ivars = [NSMutableArray array];
	Ivar *ivarList = class_copyIvarList(cls, &count);
	for (unsigned i = 0; i < count && i < kListCap; i++) {
		Ivar ivar = ivarList[i];
		[ivars addObject:@{
			@"name": [NSString stringWithUTF8String:ivar_getName(ivar)] ?: @"",
			@"type": [NSString stringWithUTF8String:ivar_getTypeEncoding(ivar)] ?: @"",
			@"offset": @(ivar_getOffset(ivar)),
		}];
	}
	free(ivarList);

	NSMutableArray *protocols = [NSMutableArray array];
	Protocol * __unsafe_unretained *protocolList = class_copyProtocolList(cls, &count);
	for (unsigned i = 0; i < count; i++) [protocols addObject:NSStringFromProtocol(protocolList[i])];
	free(protocolList);

	NSMutableArray *properties = [NSMutableArray array];
	objc_property_t *propertyList = class_copyPropertyList(cls, &count);
	for (unsigned i = 0; i < count; i++) {
		objc_property_t property = propertyList[i];
		[properties addObject:@{ @"name": [NSString stringWithUTF8String:property_getName(property)], @"attrs": [NSString stringWithUTF8String:property_getAttributes(property)] ?: @"" }];
	}
	free(propertyList);

	return @{
		@"class": name,
		@"super": supers,
		@"instance_size": @(class_getInstanceSize(cls)),
		@"ivars": ivars,
		@"protocols": protocols,
		@"properties": properties,
		@"instance_methods": MethodList(cls, NO),
		@"class_methods": MethodList(cls, YES),
	};
}

typedef int (*FTMIBridgeInitFn)(char *out, size_t outSize, const char *argument);

static NSDictionary *CmdLoad(NSDictionary *request) {
	NSString *path = request[@"path"];
	NSString *argument = request[@"arg"] ?: @"";
	if (!path) return Error(@"path required");
	void *handle = dlopen(path.fileSystemRepresentation, RTLD_NOW | RTLD_LOCAL);
	if (!handle) return Error([@"dlopen: " stringByAppendingString:([NSString stringWithUTF8String:dlerror()] ?: @"unknown error")]);
	FTMIBridgeInitFn init = (FTMIBridgeInitFn)dlsym(handle, "ftmi_bridge_init");
	if (!init) return Error(@"payload does not export ftmi_bridge_init(char *out, size_t outSize, const char *arg)");
	char buffer[16384];
	buffer[0] = 0;
	int rc;
	@try {
		rc = init(buffer, sizeof buffer, argument.UTF8String);
	} @catch (NSException *exception) {
		// Left alone, an exception on this thread ends the whole host process (Logic, 2026-12-22 00:18: a
		// payload sent a selector the receiver did not have). It is the payload's error, not the host's.
		return Error([NSString stringWithFormat:@"payload raised %@: %@", exception.name, exception.reason]);
	}
	return @{ @"rc": @(rc), @"result": [NSString stringWithUTF8String:buffer] ?: @"" };
}

static NSDictionary *HandleCommand(NSDictionary *request) {
	NSString *cmd = request[@"cmd"] ?: @"ping";
	if ([cmd isEqualToString:@"ping"])
		return @{ @"pong": @YES, @"pid": @(getpid()), @"bundle_id": NSBundle.mainBundle.bundleIdentifier ?: @"", @"process": NSProcessInfo.processInfo.processName };
	if ([cmd isEqualToString:@"info"]) return OnMainThread(^{ return AppSnapshot(); });
	if ([cmd isEqualToString:@"classes"]) return CmdClasses(request);
	if ([cmd isEqualToString:@"class"]) return CmdClass(request);
	if ([cmd isEqualToString:@"load"]) return CmdLoad(request);
	return Error([NSString stringWithFormat:@"unknown command %@", cmd]);
}

static NSData *ReadLine(int fd) {
	NSMutableData *data = [NSMutableData data];
	char chunk[65536];
	for (;;) {
		ssize_t n = recv(fd, chunk, sizeof chunk, 0);
		if (n <= 0) return nil;
		[data appendBytes:chunk length:(NSUInteger)n];
		const void *newline = memchr(data.bytes, '\n', data.length);
		if (newline) return [data subdataWithRange:NSMakeRange(0, (const uint8_t *)newline - (const uint8_t *)data.bytes)];
		if (data.length > (1 << 20)) return nil;
	}
}

static void WriteAll(int fd, NSData *data) {
	const uint8_t *bytes = data.bytes;
	size_t left = data.length;
	while (left) {
		ssize_t n = write(fd, bytes, left);
		if (n <= 0) { if (n < 0 && errno == EINTR) continue; return; }
		bytes += n;
		left -= (size_t)n;
	}
}

static void Serve(int fd) {
	struct timeval timeout = { 5, 0 };
	// A client that gave up — its timeout, Ctrl-C — before the answer was ready leaves a closed socket behind. Without
	// this the write below raises SIGPIPE, which Logic does not ignore: it ends the host at once, without a crash
	// report (reproduced on minihost 2026-12-22; Tests/dialogs.py keeps it that way). With it the write just fails.
	int on = 1;
	setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof timeout);
	setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof timeout);
	NSDictionary *response;
	NSData *line = ReadLine(fd);
	id parsed = line ? [NSJSONSerialization JSONObjectWithData:line options:0 error:NULL] : nil;
	if (!parsed) response = Error(@"no JSON command (EOF, timeout or parse error)");
	else if (![parsed isKindOfClass:NSDictionary.class]) response = Error(@"command must be a JSON object");
	else response = HandleCommand(parsed);
	NSData *out = [NSJSONSerialization dataWithJSONObject:response options:0 error:NULL] ?: [@"{\"error\":\"encoding\"}" dataUsingEncoding:NSUTF8StringEncoding];
	WriteAll(fd, out);
	WriteAll(fd, [@"\n" dataUsingEncoding:NSUTF8StringEncoding]);
}

static void *ServerMain(void *unused) {
	(void)unused;
	int fd = socket(AF_UNIX, SOCK_STREAM, 0);
	if (fd < 0) return NULL;
	NSString *path = SocketPath();
	[NSFileManager.defaultManager createDirectoryAtPath:kStateDir withIntermediateDirectories:YES attributes:@{NSFilePosixPermissions : @0700} error:NULL];
	// Whoever reaches the socket can load code into this process, and /tmp is everyone's: a folder somebody else made will not do.
	struct stat folder;
	if (lstat(kStateDir.fileSystemRepresentation, &folder) != 0 || !S_ISDIR(folder.st_mode) || folder.st_uid != getuid() || (folder.st_mode & 077)) {
		NSLog(@"FTMIBridge: %@ is not a private folder of this user, no server", kStateDir);
		close(fd);
		return NULL;
	}
	struct sockaddr_un address;
	memset(&address, 0, sizeof address);
	address.sun_family = AF_UNIX;
	strlcpy(address.sun_path, path.fileSystemRepresentation, sizeof address.sun_path);
	unlink(address.sun_path);	// a stale socket of an earlier process that had the same pid
	if (bind(fd, (struct sockaddr *)&address, sizeof address) != 0 || chmod(address.sun_path, 0600) != 0 || listen(fd, 8) != 0) {
		FTMIBridgeServerNote([NSString stringWithFormat:@"server failed to bind %@", path].UTF8String);
		close(fd);
		return NULL;
	}
	FTMIBridgeServerNote([NSString stringWithFormat:@"server listening on %@", path].UTF8String);
	// Served on its own thread: a payload may sit inside the host for as long as a dialog stays open, and nothing
	// here is shared between connections — every command works on its own request, buffer and semaphore.
	dispatch_queue_t clients = dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0);
	for (;;) {
		int client = accept(fd, NULL, NULL);
		if (client < 0) { if (errno == EINTR) continue; break; }
		dispatch_async(clients, ^{
			@autoreleasepool { Serve(client); }
			close(client);
		});
	}
	close(fd);
	return NULL;
}

void FTMIBridgeServerStart(void) {
	static dispatch_once_t once;
	dispatch_once(&once, ^{
		pthread_t thread;
		if (pthread_create(&thread, NULL, ServerMain, NULL) == 0) pthread_detach(thread);
	});
}
