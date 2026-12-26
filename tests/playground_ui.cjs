// Execute the generated browser UI against a minimal DOM contract.
const assert=require("node:assert/strict");
const fs=require("node:fs");
const vm=require("node:vm");
const html=fs.readFileSync("docs/index.html","utf8");
const payload=html.match(/<script id="playground-data" type="application\/json">(.*?)<\/script>/s)[1];
const script=html.match(/<script id="playground-ui">\s*(.*?)<\/script>/s)[1];
const elements={};
for(const [,id] of html.matchAll(/id="([^"]+)"/g)){
  elements[id]={value:"",textContent:"",className:"",events:{},
    addEventListener(n,callback){this.events[n]=callback}};
}
elements["playground-data"].textContent=payload;
elements.dataset.value="issues";elements.unit.value="bytes";
vm.runInNewContext(script,{document:{getElementById:id=>elements[id]}});
assert.equal(elements.sizes.textContent,"33,522 → 1,091");
assert.equal(elements.rows.textContent,"20 / 20");
assert.match(elements.status.textContent,/PASS/);
assert.equal(JSON.parse(elements.output.textContent).issues.length,20);
elements.tight.events.click();
assert.equal(elements.budget.value,"1090");
assert.match(elements.status.textContent,/REFUSED/);
assert.equal(elements.output.textContent,"No JSON returned.");
elements.unit.value="tokens";elements.unit.events.change();
assert.equal(elements.sizes.textContent,"4,949 → 310");
assert.match(elements.command.textContent,/--encoding o200k_base --max-tokens 310/);
elements.dataset.value="usgs";elements.dataset.events.change();
assert.equal(elements.sizes.textContent,"5,940 → 1,989");
assert.equal(elements.rows.textContent,"23 / 23");
assert.equal(JSON.parse(elements.output.textContent).features.length,23);
elements.tight.events.click();
assert.equal(elements.output.textContent,"No JSON returned.");
elements.exact.events.click();
assert.equal(elements.status.className,"status pass");
elements.budget.value="0";elements.budget.events.input();
assert.match(elements.status.textContent,/Invalid/);
assert.equal(elements.output.textContent,"No JSON returned.");
console.log("Playground DOM contract passed.");
