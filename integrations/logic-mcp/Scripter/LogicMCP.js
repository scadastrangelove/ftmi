// Logic Pro MIDI FX -> Scripter. Assign each Target to a parameter on this strip.
// Only the four documented controls on channel 16 are consumed.
var PluginParameters = [
    { name: "Logic MCP 1", type: "target" },
    { name: "Logic MCP 2", type: "target" },
    { name: "Logic MCP 3", type: "target" },
    { name: "Logic MCP 4", type: "target" }
];
function HandleMIDI(event) {
    if (event instanceof ControlChange && event.channel === 16 &&
        event.number >= 80 && event.number <= 83) {
        var target = new TargetEvent();
        target.target = PluginParameters[event.number - 80].name;
        target.value = event.value / 127;
        target.send();
    } else {
        event.send();
    }
}
