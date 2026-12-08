/* 実DBのScopeと本番のイベントハンドラーで、選択と折畳みの分離を確認する。 */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const M = require("../tools/graph_demo/static/model.js");
const fixture = JSON.parse(fs.readFileSync(0,"utf8"));
class Element {
  constructor() {this.children=[];this.style={};this.events={};this.attributes={};}
  append(...children) {this.children.push(...children);}
  addEventListener(type, action) {this.events[type]=action;}
  setAttribute(name,value) {this.attributes[name]=value;}
  querySelectorAll() {return [];}
  click() {
    const event={stopped:false,stopPropagation(){this.stopped=true;}};
    this.events.click(event);
    return event;
  }
}
const rows = new Element();
const test = {rows:0,details:0,exports:[]};
const context = vm.createContext({window:{ExplorerModel:M},fixture,test,
  document:{createElement:()=>new Element(),createTextNode:text=>({text}),getElementById:()=>rows}});
const source = fs.readFileSync("tools/graph_demo/static/app.js","utf8");
const bootstrap = source.indexOf('\n$("start-replay").addEventListener');
assert.ok(bootstrap > 0);
vm.runInContext(source.slice(0,bootstrap),context);
vm.runInContext(`state.data=fixture;renderRows=()=>test.rows++;renderDetails=()=>test.details++;exportScope=id=>test.exports.push(id);`,context);
const group = M.groups(fixture).find(g=>g.id && g.ancestors.length) || M.groups(fixture).find(g=>g.id);
context.group = group;
const other = fixture.nodes.find(n=>n.kind === "agreement").id;
context.other = other;
vm.runInContext("state.selected=other;state.collapsed.add(group.id);",context);
const heading = vm.runInContext("scopeHeading(group,true)",context);
const toggle = heading.children.find(n=>n.className === "scope-toggle");
const label = heading.children.find(n=>n.className === "scope-select");
assert.equal(toggle.textContent,"▸");
assert.equal(toggle.attributes["aria-expanded"],"false");
assert.equal(toggle.click().stopped,true);
assert.equal(vm.runInContext("state.collapsed.has(group.id)",context),false);
assert.equal(vm.runInContext("state.selected",context),other);
assert.equal(test.details,0);
vm.runInContext("state.collapsed.add(group.id)",context);
assert.equal(label.click().stopped,true);
assert.equal(vm.runInContext("state.selected",context),group.id);
assert.equal(vm.runInContext("state.collapsed.has(group.id)",context),true);
assert.equal(test.details,1);
const exportButton = vm.runInContext("exportButton(group.id)",context);
assert.equal(exportButton.click().stopped,true);
assert.deepEqual(test.exports,[group.id]);
assert.equal(test.details,1);
vm.runInContext("select(group.id)",context);
assert.equal(vm.runInContext("state.collapsed.has(group.id)",context),false);
assert.equal(test.details,2);
console.log("Scopeの矢印・詳細・Markdown出力の操作分離: 合格");
