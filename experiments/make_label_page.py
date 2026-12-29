"""做一张本机打分页，让作者自己盲标 60 条。

    python experiments/make_label_page.py      # 写出 local/作者打分页.html，双击打开

页面上只有评论标题和正文，没有星级、标准答案和任何方法的结果。标到一半关掉，下次打开接着标。
标完点「保存结果」，得到 author_labels.json，再运行 score_author.py。页面里有评论原文，只放在本机。
"""
import csv
import json
import random

from common import DATA, LOCAL, SKILL, raw_reviews

from gfw import llm

N, SEED = 60, 606


def choose(rows: list[dict]) -> list[str]:
    """从标过标准答案的评论里随机抽 60 条，顺序打乱。只从检验段抽，因为报告的准确率就是在这一段上算的。"""
    keys = sorted(r["key"] for r in rows if r["split"] == "test")
    random.Random(SEED).shuffle(keys)
    return keys[:N]


PAGE = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>作者打分页</title><style>
:root{color-scheme:light dark;--bg:#f6f7f9;--card:#fff;--ink:#1c2430;--soft:#5b6675;--line:#d5dae1;--on:#1f5fbf}
@media(prefers-color-scheme:dark){:root{--bg:#14181e;--card:#1d232b;--ink:#e8ecf1;--soft:#a3adba;--line:#38414d;--on:#7fb0ff}}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:760px;margin:auto;padding:16px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:12px 0}
h1{font-size:20px}.t{font-weight:700}.b{white-space:pre-wrap;overflow-wrap:anywhere}label{display:block;padding:8px 0;border-top:1px solid var(--line)}
small{color:var(--soft);display:block;margin-left:28px}input{width:18px;height:18px;vertical-align:-3px;margin-right:8px}
button{font:inherit;padding:10px 16px;border-radius:8px;border:1px solid var(--line);background:var(--card);color:var(--ink);margin:4px 8px 4px 0}
button.p{background:var(--on);color:var(--card);border-color:var(--on)}</style><main><h1>作者打分页</h1>
<p>看标题和正文，勾选玩家抱怨、报告故障或提出要求的类别，可以多选。只是夸奖、或者没说具体事的，选「没有具体问题」。请先不要看仓库里的标准答案。</p>
<p id="p" aria-live="polite"></p><div class="card"><div class="t" id="t"></div><div class="b" id="b"></div></div><div class="card" id="c"></div>
<button id="prev">上一条</button><button id="next" class="p">下一条</button><button id="save">保存结果</button>
<script>const D=__DATA__,L=__LABELS__,S='sgf-author-v1';let a=JSON.parse(localStorage.getItem(S)||'{}'),i=0;
while(i<D.length-1&&a[D[i].key])i++;const $=x=>document.getElementById(x);
function draw(){const d=D[i],v=a[d.key]||[];$('t').textContent=d.title;$('b').textContent=d.text;
$('p').textContent=`第 ${i+1} 条，共 ${D.length} 条；已标 ${Object.keys(a).length} 条`;$('c').textContent='';
for(const [k,n,s] of [...L,['none','没有具体问题','只夸、只骂、看不出具体什么事']]){const l=document.createElement('label'),c=document.createElement('input'),m=document.createElement('small');
c.type='checkbox';c.checked=v.includes(k);c.onchange=()=>{let w=new Set(a[d.key]||[]);if(c.checked){if(k==='none')w=new Set();else w.delete('none');w.add(k)}else w.delete(k);
if(w.size)a[d.key]=[...w];else delete a[d.key];localStorage.setItem(S,JSON.stringify(a));draw()};m.textContent=s;l.append(c,n,m);$('c').append(l)}}
$('prev').onclick=()=>{i=Math.max(0,i-1);draw();scrollTo(0,0)};$('next').onclick=()=>{i=Math.min(D.length-1,i+1);draw();scrollTo(0,0)};
$('save').onclick=()=>{const b=new Blob([JSON.stringify(a,null,1)],{type:'application/json'}),u=document.createElement('a');u.href=URL.createObjectURL(b);u.download='author_labels.json';u.click()};draw()</script></main></html>
"""


def main():
    with open(DATA / "gold.csv", encoding="utf-8") as f:
        keys = choose(list(csv.DictReader(f)))
    raw, labels = raw_reviews(), llm.load_labels(SKILL / "config")
    data = [{"key": k, "title": raw[k]["title"], "text": raw[k]["text"]} for k in keys]
    safe = lambda o: json.dumps(o, ensure_ascii=False).replace("</", "<\\/")        # noqa: E731
    page = PAGE.replace("__DATA__", safe(data)).replace("__LABELS__", safe([[k, v["name"], v["def"] + "注意：" + v["edge"]] for k, v in labels.items()]))
    out = LOCAL / "作者打分页.html"
    out.write_text(page, encoding="utf-8", newline="\n")
    (DATA / "author_sample.json").write_text(json.dumps(keys, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(out, len(data), "条")


if __name__ == "__main__":
    main()
