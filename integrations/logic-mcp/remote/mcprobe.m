// mcprobe: does a plain macOS process see Logic as a MultipeerConnectivity peer — the transport Logic
// Remote runs on (service type "apple-lgremote"; the client's MAPeerRouter is the reference).
//
//   mcprobe browse [seconds]        passive: lists the peers that advertise apple-lgremote. Sends nothing.
//   mcprobe invite <peer name> [seconds] [file] [<address> <json>]...   sends the invitation the client sends, then the two handshake messages
//                                   (/protocolVersion, /jsonSupport), and prints what comes back for so many seconds (25)
//                                   (FTMI_DEVICE_TYPE=<n> names another kind of remote than 1, FTMI_JSON=1 says JSON is
//                                   understood)
//                                   after the connection; the packets as they came go to the file. Sends no command
//                                   but the messages named: three seconds after the connection, two seconds apart.
//                                   An argument JSON cannot hold (data) comes as @<property list file> or =<base64>.
//                                   Waits up to two minutes: Logic asks its user first.
//   mcprobe commands <peer name> [seconds] [file] [<address> <json>]...   the same, and asks for Logic's table of key
//                                   commands the way a Logic Remote does (/keyCommand/groupsQuery, then commandsQuery for
//                                   each group); the answers are in the file. Runs none of them.
//   mcprobe talk <peer name> [seconds] [file]     the same, and sends what comes on its standard input, a line each:
//                                   <address> <json or @property list file>; ends with the input. For a caller that reads
//                                   the answers as they come and decides what to say next. The file "-" is the standard
//                                   output: the packets go there, as in a file, the log to the standard error, and nothing
//                                   of the project is written to a disk. The line ":commands 0" asks for the command table.
//                                   Up to a day.
//   mcprobe relay <peer name> [seconds] [file]    stands between a Logic Remote and that Logic: announces itself with
//                                   Logic's own announcement; when a remote connects to it, connects to Logic with the
//                                   remote's own invitation (Logic asks its user), then passes every packet on unchanged,
//                                   both ways, and records them. Sends nothing of its own.
//   mcprobe replay <file>           prints a recorded session again. No network.
//   mcprobe accept <seconds> -      the same as a stand-in Logic for tests: packets and lines as with talk
//                                   (FTMI_PROTOCOL=<n> is announced instead of 8)
//   mcprobe accept [seconds]        advertises like Logic does and accepts any invitation — the other end of
//                                   `invite`, to check the transport without Logic (two processes, one Mac).
//
// Wire format, read from the code of the Logic Remote 1.3.2 client and of Logic 10.6.2's MACore:
//   packet = tag byte + body; bit 7 of the tag: the body is compressed; low bits: 1 binary plist,
//   2 NSKeyedArchiver, 4 JSON. The body is { "<address>": <argument> } or an array of such dictionaries.

#import <Foundation/Foundation.h>
#import <MultipeerConnectivity/MultipeerConnectivity.h>
#import <zlib.h>

static NSString * const kServiceType = @"apple-lgremote";
static NSString * const kPeerName = @"scadasl FTMI";	// the name Logic shows when this probe asks to connect
static NSString * const kAcceptorName = @"scadasl FTMI (acceptor)";	// the test double of the control experiment
static const NSInteger kProtocolVersion = 8;	// what Logic 10.6.2 advertises

static FILE *gLog;	// where the log goes: the standard output, or the standard error when packets take that

static NSString *Shorten(id text) {
	NSString *string = [text description];
	return string.length > 220 ? [[string substringToIndex:220] stringByAppendingString:@"…"] : string;
}

@interface Probe : NSObject <MCNearbyServiceBrowserDelegate, MCNearbyServiceAdvertiserDelegate, MCSessionDelegate>
@property (strong) MCNearbyServiceBrowser *browser;
@property (strong) MCNearbyServiceAdvertiser *advertiser;
@property (strong) MCSession *session;
@property (strong) MCPeerID *remote;
@property (strong) MCPeerID *local;	// one object for browser, advertiser and session: two with the same name are two peers,
									// and the session never comes up (until 2026-12-22 this probe made two)
@property (assign) NSInteger version;	// the other side's own, from its announcement
@property (strong) NSDate *connectedAt;
@property (strong) NSFileHandle *record;
@property (strong) NSMutableArray<NSArray *> *toSay;	// {address, argument}, in order
@property (assign) NSUInteger said;
@property (assign) BOOL wantsCommands;
// relay: "session" is the one with Logic, "device" the one with the remote
@property (assign) BOOL relay;
@property (strong) MCPeerID *target, *devicePeer;
@property (strong) MCSession *device;
@property (copy) void (^admit)(BOOL);	// the remote's invitation, answered once Logic has let us in
@property (strong) NSMutableArray<NSData *> *held;	// for whichever side is not up yet
@property (strong) NSMutableArray<MCPeerID *> *peers;	// in the order found
@property (strong) NSDate *started;
@property (copy) NSString *inviteName;
@property (assign) BOOL done;
@property (assign) NSUInteger packets;
@end

@implementation Probe

- (void)log:(NSString *)format, ... {
	va_list args;
	va_start(args, format);
	NSString *text = [[NSString alloc] initWithFormat:format arguments:args];
	va_end(args);
	fprintf(gLog, "%6.1fs  %s\n", [[NSDate date] timeIntervalSinceDate:self.started], text.UTF8String);
	fflush(gLog);
}

- (instancetype)initWithInviteName:(NSString *)inviteName accepting:(BOOL)accepting {
	if ((self = [super init])) {
		_inviteName = [inviteName copy];
		_peers = [NSMutableArray array];
		_started = [NSDate date];
		// Another device every time, on purpose: to a peer it still counts as connected (one that was killed, say) Logic does not
		// answer until its own timeout, eleven seconds or so. A new one it lets in at once, beside the old.
		MCPeerID *local = _local = [[MCPeerID alloc] initWithDisplayName:accepting ? kAcceptorName : kPeerName];
		_version = getenv("FTMI_PROTOCOL") ? atoi(getenv("FTMI_PROTOCOL")) : kProtocolVersion;
		_browser = [[MCNearbyServiceBrowser alloc] initWithPeer:local serviceType:kServiceType];
		_browser.delegate = self;
		[_browser startBrowsingForPeers];
		if (accepting) {	// what Logic's -[MAPeerRouter startAdvertising] advertises
			_advertiser = [[MCNearbyServiceAdvertiser alloc] initWithPeer:local discoveryInfo:@{@"/hostType": @"0", @"/protocolVersion": @(_version).stringValue} serviceType:kServiceType];
			_advertiser.delegate = self;
			[_advertiser startAdvertisingPeer];
		}
	}
	return self;
}

#pragma mark - accepting (control: the other end of `invite`)

- (void)advertiser:(MCNearbyServiceAdvertiser *)advertiser didReceiveInvitationFromPeer:(MCPeerID *)peerID withContext:(NSData *)context invitationHandler:(void (^)(BOOL, MCSession *))invitationHandler {
	[self log:@"invitation from %@ (context %lu bytes)", peerID.displayName, (unsigned long)context.length];
	if (self.relay) {
		if (self.device) { invitationHandler(NO, nil); return; }
		self.devicePeer = peerID;
		self.held = [NSMutableArray array];
		MCSession *device = self.device = [[MCSession alloc] initWithPeer:self.local securityIdentity:nil encryptionPreference:MCEncryptionOptional];
		device.delegate = self;
		self.admit = ^(BOOL yes) { invitationHandler(yes, yes ? device : nil); };
		[self connectTo:self.target context:context];
		return;
	}
	self.remote = peerID;
	@synchronized (self) {	// one session for all, as in Logic's MAPeerRouter
		if (!self.session) {
			self.session = [[MCSession alloc] initWithPeer:self.local securityIdentity:nil encryptionPreference:MCEncryptionNone];
			self.session.delegate = self;
		}
		invitationHandler(YES, self.session);
	}
}

- (void)advertiser:(MCNearbyServiceAdvertiser *)advertiser didNotStartAdvertisingPeer:(NSError *)error {
	[self log:@"advertiser failed: %@", error];
	self.done = YES;
}

#pragma mark - browsing

- (void)browser:(MCNearbyServiceBrowser *)browser foundPeer:(MCPeerID *)peerID withDiscoveryInfo:(NSDictionary<NSString *, NSString *> *)info {
	if (![self.peers containsObject:peerID]) [self.peers addObject:peerID];
	[self log:@"found  %@  info=%@", peerID.displayName, info];
	if (self.relay) {	// announce ourselves as that Logic announces itself
		if (![peerID.displayName isEqualToString:self.inviteName] || self.target) return;
		self.target = peerID;
		self.advertiser = [[MCNearbyServiceAdvertiser alloc] initWithPeer:self.local discoveryInfo:info serviceType:kServiceType];
		self.advertiser.delegate = self;
		[self.advertiser startAdvertisingPeer];
		[self log:@"relay to %@ is up: choose \"%@\" in Logic Remote", peerID.displayName, self.local.displayName];
		return;
	}
	if ([peerID.displayName isEqualToString:self.inviteName] && !self.session) {
		if ([info[@"/protocolVersion"] integerValue] > 0) self.version = [info[@"/protocolVersion"] integerValue];
		[self connectTo:peerID context:nil];
	}
}

- (void)browser:(MCNearbyServiceBrowser *)browser lostPeer:(MCPeerID *)peerID {
	[self log:@"lost   %@", peerID.displayName];
}

- (void)browser:(MCNearbyServiceBrowser *)browser didNotStartBrowsingForPeers:(NSError *)error {
	[self log:@"browser failed: %@", error];
	self.done = YES;
}

#pragma mark - the wire format

- (NSData *)packetWithAddress:(NSString *)address argument:(id)argument {
	NSError *error = nil;
	NSData *body = [NSPropertyListSerialization dataWithPropertyList:@{address: argument} format:NSPropertyListBinaryFormat_v1_0 options:0 error:&error];
	NSMutableData *packet = [NSMutableData dataWithLength:1];
	((uint8_t *)packet.mutableBytes)[0] = 1;	// a binary property list follows
	[packet appendData:body];
	return packet;
}

+ (NSData *)inflate:(NSData *)data {
	// "MAZP", two bytes (00 0a), the length as it was (big-endian, four bytes), then a zlib stream (seen from Logic 2026-12-22)
	if (data.length > 10 && !memcmp(data.bytes, "MAZP", 4)) data = [data subdataWithRange:NSMakeRange(10, data.length - 10)];
	for (NSNumber *window in @[@-15, @15]) {	// raw deflate, then zlib-wrapped
		int windowBits = window.intValue;
		z_stream stream = {0};
		if (inflateInit2(&stream, windowBits) != Z_OK) continue;
		NSMutableData *output = [NSMutableData dataWithLength:1 << 16];
		stream.next_in = (Bytef *)data.bytes;
		stream.avail_in = (uInt)data.length;
		int status;
		do {
			stream.next_out = (Bytef *)output.mutableBytes + stream.total_out;
			stream.avail_out = (uInt)(output.length - stream.total_out);
			status = inflate(&stream, Z_NO_FLUSH);
			if (status == Z_OK && output.length - stream.total_out == 0) output.length += 1 << 16;
		} while (status == Z_OK);
		inflateEnd(&stream);
		if (status == Z_STREAM_END) {
			output.length = stream.total_out;
			return output;
		}
	}
	return nil;
}

- (NSString *)describePacket:(NSData *)data {	// what is printed must never cost the connection: the record has the bytes
	@try { return [self describe:data]; } @catch (NSException *exception) { return [NSString stringWithFormat:@"%lu bytes, not described: %@", (unsigned long)data.length, exception.reason]; }
}

- (NSString *)describe:(NSData *)data {
	if (data.length < 1) return @"(empty packet)";
	uint8_t tag = ((const uint8_t *)data.bytes)[0];
	NSData *body = [data subdataWithRange:NSMakeRange(1, data.length - 1)];
	NSString *compression = @"";
	if (tag & 0x80) {
		body = [Probe inflate:body];
		if (!body) return [NSString stringWithFormat:@"tag %#x, %lu bytes, compressed some other way", tag, (unsigned long)data.length];
		compression = @", compressed";
	}
	id object = nil;
	NSString *format;
	NSError *error = nil;
	switch (tag & 0xF) {
		case 1: format = @"plist"; object = [NSPropertyListSerialization propertyListWithData:body options:0 format:NULL error:&error]; break;
		case 2: format = @"archive"; object = [NSKeyedUnarchiver unarchivedObjectOfClasses:[NSSet setWithObjects:NSDictionary.class, NSString.class, NSNumber.class, NSArray.class, NSURL.class, NSIndexPath.class, nil] fromData:body error:&error]; break;
		case 4: format = @"json"; object = [NSJSONSerialization JSONObjectWithData:body options:0 error:&error]; break;
		default: format = @"unknown format"; break;
	}
	NSMutableArray *lines = [NSMutableArray arrayWithObject:[NSString stringWithFormat:@"tag %#x, %lu bytes, %@", tag, (unsigned long)data.length, format]];
	if ([object isKindOfClass:NSDictionary.class]) {
		[(NSDictionary *)object enumerateKeysAndObjectsUsingBlock:^(id key, id value, BOOL *stop) {
			[lines addObject:[NSString stringWithFormat:@"    %@ = %@", key, Shorten(value)]];
		}];
	} else if ([object isKindOfClass:NSArray.class]) {
		[lines addObject:[NSString stringWithFormat:@"    %lu messages", (unsigned long)[(NSArray *)object count]]];
		for (id message in (NSArray *)object) [lines addObject:[NSString stringWithFormat:@"    %@", Shorten(message)]];
	} else {
		[lines addObject:[NSString stringWithFormat:@"    %@ %@", object ? [NSString stringWithFormat:@"(%@)", [object class]] : @"(undecodable)", error.localizedDescription ?: @""]];
	}
	return [[lines componentsJoinedByString:@"\n         "] stringByAppendingString:compression];
}

- (void)sendAddress:(NSString *)address argument:(id)argument {
	NSError *error = nil;
	NSData *packet = [self packetWithAddress:address argument:argument];
	BOOL sent = [self.session sendData:packet toPeers:@[self.remote] withMode:MCSessionSendDataReliable error:&error];
	[self log:@"sent   %@ %@  -> %@", address, argument, sent ? @"ok" : error.localizedDescription];
}

// What commandsQuery takes (read from -[LgLogicRemoteMessageRouter routeMessage:withArgument:] of 10.6.2): a keyed archive
// of { groupName, requestRange }, compressed.
+ (NSData *)commandsOfGroup:(NSString *)group count:(NSUInteger)count {
	NSData *plain = [NSKeyedArchiver archivedDataWithRootObject:@{ @"groupName": group, @"requestRange": [NSValue valueWithRange:NSMakeRange(0, count)] } requiringSecureCoding:NO error:NULL];
	uLongf size = compressBound(plain.length);
	NSMutableData *packed = [NSMutableData dataWithBytes:"MAZP\x00\x0a" length:6];
	uint32_t length = CFSwapInt32HostToBig((uint32_t)plain.length);
	[packed appendBytes:&length length:4];
	NSMutableData *body = [NSMutableData dataWithLength:size];
	if (compress(body.mutableBytes, &size, plain.bytes, plain.length) != Z_OK) return nil;
	body.length = size;
	[packed appendData:body];
	return packed;
}

- (void)askForGroups:(id)groups {	// the answer to groupsQuery: { groupName, commandCount } each, perhaps archived
	if ([groups isKindOfClass:NSData.class]) {
		NSData *data = groups;
		if (data.length > 10 && !memcmp(data.bytes, "MAZP", 4)) data = [Probe inflate:data];
		NSSet *classes = [NSSet setWithObjects:NSDictionary.class, NSArray.class, NSString.class, NSNumber.class, nil];
		groups = [NSKeyedUnarchiver unarchivedObjectOfClasses:classes fromData:data error:NULL] ?: [NSPropertyListSerialization propertyListWithData:data options:0 format:NULL error:NULL];
	}
	if (![groups isKindOfClass:NSArray.class]) { [self log:@"groups in a shape not known: %@", [groups class]]; return; }
	for (NSDictionary *group in groups) {
		if (![group isKindOfClass:NSDictionary.class] || ![group[@"groupName"] isKindOfClass:NSString.class]) continue;
		NSData *query = [Probe commandsOfGroup:group[@"groupName"] count:[group[@"commandCount"] unsignedIntegerValue]];
		if (query) [self sendAddress:@"/keyCommand/commandsQuery" argument:query];
	}
	[self log:@"asked for the commands of %lu groups", (unsigned long)[(NSArray *)groups count]];
}

- (void)lookFor:(NSString *)address in:(NSData *)packet {
	@try {
		if (packet.length < 2) return;
		uint8_t tag = ((const uint8_t *)packet.bytes)[0];
		NSData *body = [packet subdataWithRange:NSMakeRange(1, packet.length - 1)];
		if (tag & 0x80) body = [Probe inflate:body];
		if (!body) return;
		id object = (tag & 15) == 4 ? [NSJSONSerialization JSONObjectWithData:body options:0 error:NULL] : (tag & 15) == 1 ? [NSPropertyListSerialization propertyListWithData:body options:0 format:NULL error:NULL]
			: [NSKeyedUnarchiver unarchivedObjectOfClasses:[NSSet setWithObjects:NSDictionary.class, NSString.class, NSNumber.class, NSArray.class, NSData.class, nil] fromData:body error:NULL];
		for (id message in [object isKindOfClass:NSArray.class] ? object : object ? @[object] : @[])
			if ([message isKindOfClass:NSDictionary.class] && message[address]) { self.wantsCommands = NO; id groups = message[address]; dispatch_async(dispatch_get_main_queue(), ^{ [self askForGroups:groups]; }); return; }
	} @catch (NSException *exception) { [self log:@"looking for %@: %@", address, exception.reason]; }
}

#pragma mark - connecting

// What the client's -[MAPeerRouter connectToPeer:] does: no identity, no encryption, and the invitation
// context is a binary property list holding one number (the sender's device type).
- (void)connectTo:(MCPeerID *)peer context:(NSData *)context {
	self.remote = peer;
	self.session = [[MCSession alloc] initWithPeer:self.local securityIdentity:nil encryptionPreference:MCEncryptionOptional];	// goes along with a host that wants it and with one that does not
	self.session.delegate = self;
	NSError *error = nil;
	if (!context) context = [NSPropertyListSerialization dataWithPropertyList:@(getenv("FTMI_DEVICE_TYPE") ? atoi(getenv("FTMI_DEVICE_TYPE")) : 1) format:NSPropertyListBinaryFormat_v1_0 options:0 error:&error];
	[self log:@"inviting %@ (context %lu bytes)", peer.displayName, (unsigned long)context.length];
	[self.browser invitePeer:peer toSession:self.session withContext:context timeout:120];
}

// Both sides announce themselves as soon as the session is up (MACore's session:peer:didChangeState:).
- (void)session:(MCSession *)session peer:(MCPeerID *)peerID didChangeState:(MCSessionState)state {
	NSString *names[] = { @"not connected", @"connecting", @"connected" };
	[self log:@"session %@%@ -> %@", self.relay ? (session == self.device ? @"remote " : @"Logic ") : @"", peerID.displayName, names[state]];
	if (self.relay) { [self relaySession:session state:state]; return; }
	if (state == MCSessionStateConnected) {
		self.connectedAt = [NSDate date];
		[self sendAddress:@"/protocolVersion" argument:@(self.version)];
		[self sendAddress:@"/jsonSupport" argument:@(getenv("FTMI_JSON") != NULL)];
	}
	if (state != MCSessionStateNotConnected) return;
	if (!self.advertiser) { self.done = YES; return; }
	@synchronized (self) { if (session == self.session && !session.connectedPeers.count) self.session = nil; }	// Logic does so, and waits for the next
}

- (void)relaySession:(MCSession *)session state:(MCSessionState)state {
	if (state == MCSessionStateConnecting) return;
	BOOL up = state == MCSessionStateConnected;
	if (session == self.session && self.admit) {	// Logic's user has answered
		void (^admit)(BOOL) = self.admit;
		self.admit = nil;
		admit(up);
		if (!up) { self.session = nil; self.device = nil; }	// the remote may try again
		return;
	}
	if (!up) { [self.session disconnect]; [self.device disconnect]; self.done = YES; return; }
	if (session != self.device) return;
	self.connectedAt = [NSDate date];
	@synchronized (self) {	// what Logic said before the remote was in
		for (NSData *data in self.held) [self.device sendData:data toPeers:@[self.devicePeer] withMode:MCSessionSendDataReliable error:NULL];
		[self.held removeAllObjects];
	}
}

- (void)session:(MCSession *)session didReceiveData:(NSData *)data fromPeer:(MCPeerID *)peerID {
	BOOL fromRemote = self.relay && session == self.device;
	if (self.relay) @synchronized (self) {
		if (fromRemote) [self.session sendData:data toPeers:@[self.remote] withMode:MCSessionSendDataReliable error:NULL];
		else if (self.connectedAt) [self.device sendData:data toPeers:@[self.devicePeer] withMode:MCSessionSendDataReliable error:NULL];
		else [self.held addObject:data];
	}
	self.packets++;
	uint32_t size = (uint32_t)data.length;	// the record: time, who (0 Logic, 1 the remote), length, bytes
	uint8_t who = fromRemote;
	double now = [[NSDate date] timeIntervalSinceDate:self.started];
	@synchronized (self.record ?: self) {
		[self.record writeData:[NSData dataWithBytes:&now length:sizeof now]];
		[self.record writeData:[NSData dataWithBytes:&who length:sizeof who]];
		[self.record writeData:[NSData dataWithBytes:&size length:sizeof size]];
		[self.record writeData:data];
	}
	if (self.wantsCommands) [self lookFor:@"/keyCommand/groupsResponse" in:data];
	if (gLog != stdout) return;	// the caller reads the packets themselves
	if (!self.relay) [self log:@"data   %@", [self describePacket:data]];
	else if (self.packets % 100 == 1) [self log:@"%lu packets so far", (unsigned long)self.packets];
}

- (void)session:(MCSession *)session didReceiveCertificate:(NSArray *)certificate fromPeer:(MCPeerID *)peerID certificateHandler:(void (^)(BOOL))certificateHandler { certificateHandler(YES); }	// none is asked for: the peer was named by hand
- (void)session:(MCSession *)session didReceiveStream:(NSInputStream *)stream withName:(NSString *)streamName fromPeer:(MCPeerID *)peerID {}
- (void)session:(MCSession *)session didStartReceivingResourceWithName:(NSString *)resourceName fromPeer:(MCPeerID *)peerID withProgress:(NSProgress *)progress { [self log:@"file coming: %@", resourceName]; }
- (void)session:(MCSession *)session didFinishReceivingResourceWithName:(NSString *)resourceName fromPeer:(MCPeerID *)peerID atURL:(NSURL *)localURL withError:(NSError *)error {
	[self log:@"file %@: %@", resourceName, error.localizedDescription ?: @"received"];
	if (!self.relay || !localURL) return;
	NSURL *kept = [[NSURL fileURLWithPath:NSTemporaryDirectory()] URLByAppendingPathComponent:NSUUID.UUID.UUIDString];	// the original goes when this returns
	if (![NSFileManager.defaultManager copyItemAtURL:localURL toURL:kept error:NULL]) return;
	BOOL fromRemote = session == self.device;
	[fromRemote ? self.session : self.device sendResourceAtURL:kept withName:resourceName toPeer:fromRemote ? self.remote : self.devicePeer withCompletionHandler:^(NSError *failure) { [NSFileManager.defaultManager removeItemAtURL:kept error:NULL]; }];
}

@end

static id Argument(const char *text) {	// JSON; for what JSON cannot hold a property list, @file or =base64
	if (text[0] == '=') {
		NSData *data = [[NSData alloc] initWithBase64EncodedString:@(text + 1) options:0];
		return data ? [NSPropertyListSerialization propertyListWithData:data options:0 format:NULL error:NULL] : nil;
	}
	if (text[0] == '@') return [NSPropertyListSerialization propertyListWithData:[NSData dataWithContentsOfFile:@(text + 1)] ?: [NSData data] options:0 format:NULL error:NULL];
	return [NSJSONSerialization JSONObjectWithData:[@(text) dataUsingEncoding:NSUTF8StringEncoding] options:NSJSONReadingAllowFragments error:NULL];
}

static NSFileHandle *Record(const char *path) {
	if (!strcmp(path, "-")) { gLog = stderr; return [NSFileHandle fileHandleWithStandardOutput]; }
	[NSFileManager.defaultManager createFileAtPath:@(path) contents:nil attributes:@{NSFilePosixPermissions: @0600}];
	return [NSFileHandle fileHandleForWritingAtPath:@(path)];
}

static void Listen(Probe *probe) {	// one line of standard input, one message; its own thread, the sending on the main one
	dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
		char *line = NULL;
		size_t room = 0;
		ssize_t length;
		while ((length = getline(&line, &room, stdin)) > 0) {
			if (line[length - 1] == '\n') line[length - 1] = 0;
			char *space = strchr(line, ' ');
			if (!space) continue;
			*space = 0;
			NSString *address = @(line);
			id argument = Argument(space + 1);
			dispatch_async(dispatch_get_main_queue(), ^{
				if ([address isEqualToString:@":commands"] && probe.connectedAt) { probe.wantsCommands = YES; [probe sendAddress:@"/keyCommand/groupsQuery" argument:@0]; }
				else if (!argument) [probe log:@"no such argument for %@", address];
				else if (probe.connectedAt) [probe sendAddress:address argument:argument];
				else [probe log:@"not connected: %@ not sent", address];
			});
		}
		free(line);
		dispatch_async(dispatch_get_main_queue(), ^{ probe.done = YES; });
	});
}

int main(int argc, const char *argv[]) {
	gLog = stdout;
	@autoreleasepool {
		NSString *mode = argc > 1 ? @(argv[1]) : @"browse";
		NSInteger seconds = 8;
		Probe *probe;
		BOOL commands = [mode isEqualToString:@"commands"];
		BOOL talk = [mode isEqualToString:@"talk"];
		if (commands || talk) mode = @"invite";
		if ([mode isEqualToString:@"invite"] && argc > 2) {
			probe = [[Probe alloc] initWithInviteName:@(argv[2]) accepting:NO];
			seconds = talk ? 86400 + 130 : 130;
			if (argc > 4) probe.record = Record(argv[4]);
			probe.toSay = [NSMutableArray array];
			probe.wantsCommands = commands;
			if (talk) Listen(probe);
			if (commands) [probe.toSay addObject:@[@"/keyCommand/groupsQuery", @0]];
			for (int i = 5; i + 1 < argc; i += 2) {
				id argument = Argument(argv[i + 1]);
				if (!argument) { printf("not JSON, or no such property list: %.80s\n", argv[i + 1]); return 2; }
				[probe.toSay addObject:@[@(argv[i]), argument]];
			}
		} else if ([mode isEqualToString:@"replay"] && argc > 2) {	// a record made by invite or relay, described again; no network
			NSData *file = [NSData dataWithContentsOfFile:@(argv[2])];
			const uint8_t *bytes = file.bytes;
			probe = [Probe new];
			for (size_t at = 0; at + 13 <= file.length;) {
				double when;
				uint32_t size;
				memcpy(&when, bytes + at, sizeof when);
				memcpy(&size, bytes + at + 9, sizeof size);
				if (at + 13 + size > file.length) break;
				printf("%6.1fs  %s  %s\n", when, bytes[at + 8] ? "remote" : "Logic ", [probe describePacket:[NSData dataWithBytes:bytes + at + 13 length:size]].UTF8String);
				at += 13 + size;
			}
			return 0;
		} else if ([mode isEqualToString:@"relay"] && argc > 2) {
			probe = [[Probe alloc] initWithInviteName:@(argv[2]) accepting:NO];
			probe.relay = YES;
			seconds = argc > 3 ? atoi(argv[3]) : 600;
			if (argc > 4) {
				[NSFileManager.defaultManager createFileAtPath:@(argv[4]) contents:nil attributes:@{NSFilePosixPermissions: @0600}];
				probe.record = [NSFileHandle fileHandleForWritingAtPath:@(argv[4])];
			}
		} else if ([mode isEqualToString:@"accept"]) {
			probe = [[Probe alloc] initWithInviteName:nil accepting:YES];
			seconds = 30;
			if (argc > 2) seconds = atoi(argv[2]);
			if (argc > 3) { probe.record = Record(argv[3]); Listen(probe); }
		} else {
			probe = [[Probe alloc] initWithInviteName:nil accepting:NO];
			if (argc > 2) seconds = atoi(argv[2]);
		}
		[probe log:@"%@ %@", probe.advertiser ? @"advertising and browsing" : @"browsing for", kServiceType];
		NSDate *limit = [NSDate dateWithTimeIntervalSinceNow:seconds];
		NSTimeInterval listen = [mode isEqualToString:@"invite"] && argc > 3 ? MAX(3, MIN(talk ? 86400 : 110, atoi(argv[3]))) : 25;	// in invite mode, from the connection on
		while (!probe.done && [limit timeIntervalSinceNow] > 0) {
			[[NSRunLoop currentRunLoop] runMode:NSDefaultRunLoopMode beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.2]];
			if (talk && !probe.connectedAt && [limit timeIntervalSinceNow] < 86400) probe.done = YES;	// nobody let us in
			if (probe.connectedAt && probe.said < probe.toSay.count && -[probe.connectedAt timeIntervalSinceNow] > 3 + 2.0 * probe.said) {
				NSArray *message = probe.toSay[probe.said++];
				[probe sendAddress:message[0] argument:message[1]];
			}
			if (probe.inviteName && !probe.relay && probe.connectedAt && -[probe.connectedAt timeIntervalSinceNow] > listen) probe.done = YES;
		}
		if (probe.session) [probe.session disconnect];
		if (probe.device) [probe.device disconnect];
		[probe.browser stopBrowsingForPeers];
		// The goodbye goes out in the background. Without this second the process was gone before it: over the air the other
		// side goes on counting a remote that is not there, and a session takes eight at most.
		if (probe.session || probe.device) [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:1.0]];
		[probe log:@"peers seen: %lu, packets from Logic: %lu", (unsigned long)probe.peers.count, (unsigned long)probe.packets];
	}
	return 0;
}
