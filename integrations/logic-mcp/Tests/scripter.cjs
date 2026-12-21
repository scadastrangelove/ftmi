const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
let received = [];
class ControlChange { send() { received.push(this); } }
class TargetEvent { send() { received.push(this); } }
const context = {ControlChange, TargetEvent};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../Scripter/LogicMCP.js'), 'utf8'), context);
for (let cc = 80; cc < 84; cc++) {
    for (let val of [0, 61, 127]) {
        let event = Object.assign(new ControlChange(), { number:cc, channel:16, value:val });
        context.HandleMIDI(event);
        let target = received.shift();
        assert(target instanceof TargetEvent);
        assert.equal(target.target,'Logic MCP '+(cc-79));
        assert.equal(target.value, val/127);
    }
}
for (const other of [Object.assign(new ControlChange(),{number:80,channel:15}),Object.assign(new ControlChange(),{number:84,channel:16}),{send(){received.push(this)}}]){
    context.HandleMIDI(other);
    assert.equal(received.shift(),other);
}
assert.equal(received.length,0);
console.log('Scripter mappings + passthrough OK (mock host)');
