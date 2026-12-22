// Shared by the AU shim (bridge_au.m) and the DYLD shim (bridge_dylib.m).
// Starts the command server once per host process.
void FTMIBridgeServerStart(void);

// Appends a line to /tmp/ftmi-bridge/loaded.txt — the fallback trace when the socket is unreachable.
void FTMIBridgeServerNote(const char *what);
