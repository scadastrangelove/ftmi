// FTMIBridge as a DYLD_INSERT_LIBRARIES payload: the fallback when the host must not be
// asked to instantiate the AU (or its scan does not happen in-process).
//
//   DYLD_INSERT_LIBRARIES=/path/FTMIBridgeDylib.dylib "/Applications/Logic Pro X.app/Contents/MacOS/Logic Pro X"

#import "bridge_server.h"

__attribute__((constructor))
static void FTMIBridgeDylibInit(void) {
	FTMIBridgeServerStart();
	FTMIBridgeServerNote("dylib constructor ran");
}
