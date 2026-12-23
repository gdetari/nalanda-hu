// Run the standalone tool's own JavaScript without a browser or external packages.
const fs = require('node:fs');
const assert = require('node:assert/strict');
process.chdir(require('node:path').join(__dirname, '..'));
const read = file => fs.readFileSync(file, 'utf8');
const html = read('tibeti-atiras.html');
const script = source => source.split('<script>').at(-1).split('</script>')[0];
const ui = {};
const node = () => ({
  checked:false, value:'', textContent:'', children:[],
  append(...items){ this.children.push(...items) },
  add(item){ this.append(item) },
  replaceChildren(...items){ this.children=items },
  focus(){}
});
const doc = {querySelectorAll:()=>[], createElement:node, getElementById:id=>ui[id] ??= node()};
let clipboard;
doc.getElementById('q').value = 'སངས་རྒྱས་ཆོས་དང་';
const {toTibetan,verses,groupEntries,readPrayer,chant} = Function('document','Option','navigator',
  script(html)+';return {toTibetan,verses,groupEntries,readPrayer,chant}')(
  doc, function(label){this.label=label}, {clipboard:{writeText:s=>{clipboard=s}}});
assert.equal(ui.result.textContent, 'szang-gyé csö dang');
const tibetan = w => w.replaceAll('’',"'").split(' ').map(toTibetan).join('་')+'།';
const joined = s=>s.replace(/[ -]/g,'').toLowerCase();
function check(w,hu,name=false) {
  for(const input of [w,tibetan(w)]) {
    const result=readPrayer(input,false,name);
    assert.deepEqual(result.uncertain,[],w);
    assert.equal(result.text,hu,w);
    assert.equal(result.count,w.split(' ').length,w);
    assert.equal(joined(readPrayer(input,true).text),joined(hu),w);
  }
}
for(const [w,hu] of groupEntries) check(w,hu);
assert.equal(ui.entries.children.length,groupEntries.length);
for(const value of ['ye shes','ཡེ་ཤེས་','jésé']) {
  ui.filter.value=value;
  ui.filter.oninput();
  assert(ui.entries.children.some(row=>row.children[1].textContent==='jésé'));
}
assert.equal(readPrayer('sangs / rgyas།sangs།rgyas\nsangs\nrgyas').text,'szang gyé szang gyé\nszang\ngyé');
assert.equal(readPrayer('sangs རྒྱས་').text,'szang-gyé');
assert.equal(readPrayer('kun shes nyid').text,'künsényi');
ui.q.value='chos kyi';
ui.q.oninput();
assert.equal(ui.result.textContent,'csö kji');
ui.asName.checked=true;
ui.asName.onchange();
assert.equal(ui.result.textContent,'Csökji');
ui.q.value='dbon bar maṇi';
ui.q.oninput();
assert.equal(ui.copyQ.disabled,true);
assert.equal(ui.asName.checked,false);
assert.deepEqual(readPrayer(ui.q.value).uncertain,['maṇi']);

const guide=read('TIBETI-ATIRAS.md');
for(const line of guide.split('\n').filter(s=>s.startsWith('|') && s.includes(' → '))) {
  for(const pair of line.split('|').at(-2).split(' · ')) check(...pair.trim().split(' → '));
}
assert.equal(readPrayer("dge 'dun",true).text,'gen dün');
const tables=header=>guide.split(header).slice(1).flatMap(part=>part.split('\n\n')[0]
  .split('\n').slice(2).map(row=>row.split('|').slice(1,4).map(x=>x.trim())));
const titles=tables('| Magyar cím | Wylie | Magyar olvasat |');
const names=tables('| Név a magyar szövegben | Wylie |');
assert(names.length>=5);
for(const [,w,hu] of titles) check(w,hu);
for(const [hu,w] of names) check(w,hu,true);
assert.equal(readPrayer("padma 'byung gnas",false,true).text,'[padma] Dzsungné');
// Words and names that the rules and the embedded word list give on their own.
for(const [w,hu,name] of read('tools/check_words.tsv').trim().split('\n').map(row=>row.split('\t'))) check(w,hu,!!name);
const posts=fs.readdirSync('posts').filter(f=>f.endsWith('.md')).map(f=>read('posts/'+f));
let titleCount=0,chantCount=0;
for(const post of posts) {
  const field=key=>post.match(new RegExp(`^${key}: (.+)$`,'m'))?.[1];
  const title=field('title'),subtitle=field('tibetan_hu'),script=field('tibetan_script');
  if(subtitle) {
    assert.equal(subtitle,titles.find(([label])=>title.includes(label))?.[2],title);
    titleCount++;
  }
  // Tibetan script must give the reading printed below it.
  if(script) assert.equal(readPrayer(script).text,subtitle,script);
  const lines=post.split('\n').map(s=>s.trim());
  for(const [i,line] of lines.entries()) if(/^[\u0f00-\u0fff]/.test(line)) {
    assert.equal(lines[i+1],chant(readPrayer(line,true).text),line);
    chantCount++;
  }
}
assert(titleCount>=6&&chantCount>=5);
const prayers=[];
for(const [index,[name,rows]] of verses.entries()) {
  ui.choice.selectedIndex=index;
  ui.choice.onchange();
  ui.load.onclick();
  const readings=rows.map(([w,,english])=>{
    const repeat=english.endsWith('(3×)')?' (3×)':'',grouped=readPrayer(w).text;
    check(w,grouped);
    return [grouped+repeat,chant(readPrayer(w,true).text)+repeat];
  });
  for(const syllables of [false,true]) {
    ui.syllables.checked=syllables;
    ui.syllables.onchange();
    const expected=readings.map(row=>row[+syllables]).join('\n');
    assert.equal(ui.reading.children.map(x=>x.textContent).join('\n'),expected,name);
    assert.equal(ui.result.textContent,expected,name);
    assert.equal(ui.copyQ.disabled,false);
    for(const button of [ui.copy,ui.copyQ]) {
      clipboard=null;
      button.onclick();
      assert.equal(clipboard,expected,name);
    }
  }
  prayers.push(readings.map(row=>row[1]));
}
const mantra=prayers.pop();
for(const file of ['posts/migcema-mantra.md','draft/Migcema_mantra_atiras_HU.md','draft/Migcema_mantra_HU_jegyzetekkel.md']) {
  if(file.startsWith('draft/')&&!fs.existsSync(file)) continue;
  const text=read(file);
  for(const line of mantra) assert(text.includes(line),file+' '+line);
}
const prelim='draft/Elokeszito_imak_csiszolt_HU.md';
if(fs.existsSync(prelim)) {
  const full=read(prelim);
  const lines=full.split('\n').filter(s=>s.startsWith('_')).map(s=>s.replace(/^_|_\\?$/g,''));
  assert.deepEqual(lines,prayers.flat());
  const page=read('draft/Elokeszito_imak_csiszolt_osszevetes.html');
  const controls={};
  const preview={body:{classList:{toggle(){}}},documentElement:{style:{}},
    getElementById:k=>controls[k]??={checked:true},querySelector:()=>({offsetHeight:0})};
  const exportText=Function('document','window',script(page)+';return selected;')(preview,{addEventListener(){}});
  assert.equal(exportText(),full);
  for(const phon of [true,false]) for(const notes of [true,false]) {
    controls.phon.checked=phon;
    controls.notes.checked=notes;
    const output=exportText();
    for(const line of lines) assert.equal(output.includes(line),phon,line);
    assert.equal(output.includes('⁹'),notes);
  }
}
console.log('OK · '+groupEntries.length+' entries · '+posts.length+' posts · '+names.length+' names · '+titleCount+' subtitles · '+(prayers.flat().length+mantra.length)+' prayer lines · '+chantCount+' lines in Tibetan script in the posts');
