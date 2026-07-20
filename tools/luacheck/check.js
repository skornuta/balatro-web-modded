const fs = require('fs'), path = require('path'), luaparse = require('luaparse');
const root = path.resolve(process.argv[2]);
let bad = 0, count = 0;
(function walk(d){ for (const e of fs.readdirSync(d, {withFileTypes:true})) {
  const p = path.join(d, e.name);
  if (e.isDirectory()) walk(p);
  else if (e.name.endsWith('.lua')) {
    count++;
    try { luaparse.parse(fs.readFileSync(p, 'utf8'), {luaVersion: '5.1'}); }
    catch (err) { bad++; console.log('SYNTAX ERROR:', path.relative(root, p), '-', err.message); }
  }
}})(root);
console.log(`checked ${count} lua files, ${bad} error(s)`);
process.exit(bad ? 1 : 0);
