"""Narrow, resumable collection for the approved 25 Lenin works (v0.3.0)."""
from __future__ import annotations
import argparse, hashlib, json, re
from pathlib import Path
from urllib.parse import urljoin, urldefrag
import httpx
from bs4 import BeautifulSoup
from collections import Counter
from organize_more import SourcePage
from collect import ROOT, get, load, save

BASE = 'https://www.marxists.org/chinese/'
BATCH = 'lenin-v030'
VOLUMES = ['01','03','06','08','11','17','18','23','25','27','29','31','33','34','37','39','41','43']
SEEDS = ['lenin/index.htm','lenin-cworks/index.htm','lenin/selectedworks/selectedWorks-index.htm'] + ['lenin-cworks/'+v+'/index.htm' for v in VOLUMES]
PATTERN = re.compile('人民之友|经验批判|辩证法问题|战斗唯物|马克思主义和修正|三个来源|资本主义的发展|帝国主义是|怎么办|进一步|两种策略|幼稚病|这次革命|国家与革命|叛徒考茨基|民族自决权|殖民地问题提纲|自治化|当前任务|专政时代的经济|论粮食税|论合作社|论我国革命|怎样改组|宁肯少些')

def soup_for(record):
    raw = (ROOT/record['path']).read_bytes()
    match = re.search(br'charset\s*=\s*[\'\"]?([\w-]+)',raw[:1500],re.I)
    enc = match[1].decode().lower() if match else 'utf-8'
    if enc in {'gb2312','gbk'}: enc='gb18030'
    return BeautifulSoup(raw.decode(enc),'html.parser')

def seed():
    data=load()
    with httpx.Client(timeout=90,follow_redirects=True) as client:
        for rel in SEEDS:
            r=get(BASE+rel,data,client,kind='lenin_directory',title=rel,group=BATCH)
            if r.get('path'):
                s=soup_for(r)
                matches=[]
                for a in s.find_all('a',href=True):
                    label=a.get_text(' ',strip=True)
                    if PATTERN.search(label): matches.append({'title':label,'url':urljoin(r['url'],a['href'])})
                print(json.dumps({'directory':rel,'matches':matches},ensure_ascii=False),flush=True)
    save(data)

# The work list comes from the approved design, never from the historical inventory.
def cw(volume, *numbers):
    return [f'lenin-cworks/{volume:02}/{n:03}.htm' for n in numbers]
WORKS = [
 ('friends-of-the-people','什么是“人民之友”以及他们如何攻击社会民主党人？',1,cw(1,4,5),'1894年春夏','第一编和第三编及其附录、出版者说明；第二编历史未存，不是下载缺失。'),
 ('materialism-and-empirio-criticism','唯物主义和经验批判主义',18,cw(18,*range(2,12)),'1908年2—10月','两版序言、代绪论、六章、结论、第四章第1节补充；不收入涅夫斯基独立撰写的附录论文。'),
 ('on-the-question-of-dialectics','谈谈辩证法问题',None,['https://www.xaipe.edu.cn/szb/info/1086/1291.htm'],'1915年','仅独立短文，不收入整部《哲学笔记》。'),
 ('militant-materialism','论战斗唯物主义的意义',43,cw(43,4),'1922年3月12日',''),
 ('marxism-and-revisionism','马克思主义和修正主义',17,cw(17,3),'1908年4月3日〔16日〕以前',''),
 ('three-sources-of-marxism','马克思主义的三个来源和三个组成部分',23,cw(23,16),'1913年3月',''),
 ('development-of-capitalism-in-russia','俄国资本主义的发展',3,cw(3,*range(3,12)),'1895年底—1899年1月','完整范围应含两版序言、八章及三个统计附录；不采用缺附录正文充作全书。'),
 ('imperialism-highest-stage','帝国主义是资本主义的最高阶段',27,cw(27,41),'1916年1—6月','序言、法文版和德文版序言及十章。'),
 ('what-is-to-be-done','怎么办？',6,cw(6,*range(3,11)),'1901年秋—1902年2月','序言、五章、结束语及本书附录；不增收另列的更正文献。'),
 ('one-step-forward-two-steps-back','进一步，退两步',8,cw(8,28),'1904年2—5月','序言、全部分节及附录。'),
 ('two-tactics-of-social-democracy','社会民主党在民主革命中的两种策略',11,[f'lenin-cworks/11/001-{i:02}.htm' for i in range(15)],'1905年6—7月',''),
 ('left-wing-communism','共产主义运动中的“左派”幼稚病',39,cw(39,1),'1920年4—5月','十章、补充及附信。'),
 ('april-theses','论无产阶级在这次革命中的任务',29,cw(29,17),'1917年4月4日和5日〔17日和18日〕','四月提纲全文。'),
 ('state-and-revolution','国家与革命',31,cw(31,*range(1,9)),'1917年8—9月','两版序言、现存六章及第一版跋；计划第七章未写成。'),
 ('proletarian-revolution-and-kautsky','无产阶级革命和叛徒考茨基',35,cw(35,55),'1918年10—11月','序言、八节及两个附录。'),
 ('right-of-nations-to-self-determination','论民族自决权',25,cw(25,48),'1914年2—5月',''),
 ('national-and-colonial-questions','民族和殖民地问题提纲初稿',None,['lenin/marxist.org-chinese-lenin-19200605.htm'],'1920年6月5日','为共产国际第二次代表大会草拟的十二条提纲及前言。'),
 ('nationalities-or-autonomisation','关于民族或“自治化”问题',43,cw(43,98),'1922年12月30—31日','包含12月30日和31日两部分。'),
 ('immediate-tasks-of-soviet-government','苏维埃政权的当前任务',34,cw(34,11),'1918年4月','采用正式发表稿，不增收初稿或另次会议报告。'),
 ('economics-and-politics-of-dictatorship','无产阶级专政时代的经济和政治',37,cw(37,49),'1919年10月30日','按源页现存文字整理；保留原作未写完说明。'),
 ('tax-in-kind','论粮食税',41,cw(41,18),'1921年4月21日',''),
 ('on-cooperation','论合作社',43,cw(43,100),'1923年1月4日和6日','两部分口授稿。'),
 ('our-revolution','论我国革命',43,cw(43,101),'1923年1月16日和17日','评尼·苏汉诺夫的札记。'),
 ('reorganise-workers-and-peasants-inspection','我们怎样改组工农检查院',43,cw(43,102),'1923年1月23日','向党的第十二次代表大会提出的建议。'),
 ('better-fewer-but-better','宁肯少些，但要好些',43,cw(43,103),'1923年3月2日',''),
]

def work_urls(work):
    return [p if p.startswith('https://') else BASE+p for p in work[3]]

def fetch():
    data=load()
    with httpx.Client(timeout=90,follow_redirects=True) as client:
        for work in WORKS:
            count=0
            for url in work_urls(work):
                rec=get(url,data,client,kind='lenin_work_part',title=work[1],group=BATCH)
                if rec.get('path'):
                    soup=soup_for(rec); count+=len(soup.get_text())
                    # Site furniture is excluded by the same boundary as conversion.
                    nav=soup.find('hr',attrs={'color':re.compile('^#808080$',re.I)})
                    roots=list(nav.next_siblings) if nav else []
                    imgs=[im for root in roots if hasattr(root,'find_all') for im in root.find_all('img')]
                    for im in imgs:
                        image_url=urljoin(url,im['src'])
                        get(image_url,data,client,kind='lenin_attachment',title=im.get('alt','原页图片'),group=BATCH)
                else: print(json.dumps({'error':rec},ensure_ascii=False),flush=True)
            print(json.dumps({'title':work[1],'pages':len(work[3]),'source_chars':count},ensure_ascii=False),flush=True)
    save(data)

class LeninPage(SourcePage):
    """Reuse the existing renderer, adapting nested notes and the university page."""
    def __init__(self, source, sources):
        self.source, self.sources = source, sources
        soup=soup_for(source)
        self.encoding='gb18030' if 'gb2312' in str(soup.meta) else 'utf-8'
        raw=(ROOT/source['path']).read_bytes()
        match=re.search(br'charset\s*=\s*[\'\"]?([\w-]+)',raw[:1500],re.I)
        self.encoding=match[1].decode().lower() if match else 'utf-8'
        if self.encoding in {'gbk','gb2312'}:self.encoding='gb18030'
        self.root=BeautifulSoup('<main></main>','html.parser').main
        self.endnotes=[]
        if source['url'].startswith('https://www.xaipe.edu.cn/'):
            content=soup.select_one('.v_news_content')
            assert content is not None
            marker=content.find(string=lambda t:t.strip()=='【正文】').parent
            cursor=marker
            while cursor is not content:
                for node in list(cursor.next_siblings):self.root.append(node.extract())
                cursor=cursor.parent
            for node in self.root.find_all(string=re.compile('◎第[0-9]+页◎')):
                node.replace_with(re.sub('◎第[0-9]+页◎','',str(node)))
        else:
            nav=soup.find('hr',attrs={'color':re.compile('^#808080$',re.I)})
            assert nav is not None,source['url']
            for node in list(nav.next_siblings):self.root.append(node.extract())
            for p in list(self.root.find_all('p')):
                labels={a.get_text(strip=True) for a in p.find_all('a')}
                if '回目录' in labels and labels <= {'上一篇','下一篇','回目录'}:p.extract()
            boundary=self.root.find('hr',attrs={'color':re.compile('^#C0C0C0$',re.I),'width':'60%'})
            if boundary:
                # The book page /08/028 has an unclosed wrapper around the notes.
                # Collect tails from the boundary outwards, preserving their order.
                cursor=boundary
                while cursor is not self.root:
                    self.endnotes.extend(n.extract() for n in list(cursor.next_siblings))
                    cursor=cursor.parent
                boundary.extract()
        self.visited=Counter();self.image_urls=[];self.tables=0

    def image(self,node):
        url=urljoin(self.source['url'],node['src'])
        self.image_urls.append(url)
        return url

def inspect():
    data=load(); sources={r['url']:r for r in data['sources']}
    result=[]
    for w in WORKS:
        pages=[]
        for url in work_urls(w):
            r=sources.get(url)
            if not r or not r.get('path'):
                pages.append({'url':url,'missing':True});continue
            if r.get('path'):
                p=LeninPage(r,sources)
                text=p.root.get_text(' ',strip=True)
                page={'url':url,'chars':len(text),'begin':text[:180],'end':text[-330:], 'headings':[x.get_text(' ',strip=True) for x in p.root.select('h1,h2,h3,h4,.title0,.title1,.title2,.title3')], 'notes_chars':sum(len(x.get_text() if hasattr(x,'get_text') else str(x)) for x in p.endnotes), 'images':[i.get('src') for i in p.root.find_all('img')],'tables':len(p.root.find_all('table'))}
            else: page={'url':url,'custom_template':True,'chars':len(s.get_text())}
            pages.append(page)
        result.append({'slug':w[0],'title':w[1],'pages':pages})
    target=ROOT/'checks'/'lenin-v030';target.mkdir(parents=True,exist_ok=True)
    (target/'source-inspection.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    for w in result:
        print(json.dumps(w,ensure_ascii=False),flush=True)


CHECKS=ROOT/'checks'/'lenin-v030'
SKILL=ROOT.parent/'marxism-skill'
EXCLUDED_ILLUSTRATIONS={BASE+'lenin-cworks/01/012.jpg'}|{BASE+'lenin-cworks/03/'+n for n in ['01.jpg','02.jpg','03.jpg','04.jpg','05.jpg','06.jpg']}
FIRST_PUBLISHED=['1894','1909','1925','1922','1908','1913','1899','1917','1902','1904','1905','1920','1917','1918','1918','1914','1920','1956','1918','1919','1921','1923','1923','1923','1923']

TEXT_ONLY_LIMITS={
    'friends-of-the-people':'文字整理本；未收入原页5张统计图表：按役畜分类的农户比较表、附录一3幅家庭收支综合表、职业人口统计表，不含这些表的完整逐项数值；原著表题、说明、原注及正文已列数字保留。',
    'materialism-and-empirio-criticism':'文字整理本；省略撞击方向和毕尔生物理世界模型2张辅助示意图，相邻原著解释保留。',
    'one-step-forward-two-steps-back':'文字整理本；省略代表大会表决分布图及图例，保留作者对A—E各类表决的连续文字说明，不提供原图的视觉对照。',
    'economics-and-politics-of-dictatorship':'文字整理本；未收入苏维埃俄国26省粮食生产与消费统计表，不含该表的完整逐项数值；保留相邻分析和正文已经列出的数字。',
}

def text_only_policy(slug, filename):
    policies={
      ('friends-of-the-people','005-1.jpg'):('按役畜分类的农户比较表','numeric_details_omitted','本稿未收入此处按役畜分类的农户数表；相邻原著文字及其中已列数字保留。'),
      ('friends-of-the-people','005-2.jpg'):('附录一家庭收支综合表第一幅','numeric_details_omitted','本稿未收入附录一的三幅家庭收支统计表；此处保留原著的表题和编制说明。'),
      ('friends-of-the-people','005-3.jpg'):('附录一家庭收支综合表第二幅','numeric_details_omitted',''),
      ('friends-of-the-people','005-4.jpg'):('附录一家庭收支综合表第三幅','numeric_details_omitted',''),
      ('friends-of-the-people','005-5.jpg'):('欧俄职业人口统计表','numeric_details_omitted','本稿未收入此处职业人口数表；前后原注中的总数和分析保留。'),
      ('materialism-and-empirio-criticism','006-1.png'):('彼得楚尔特的AB撞击方向示意图','adjacent_prose_explains_diagram','本稿省略此处撞击方向示意图，相邻原著对AB、C、D、F方向的讨论保留。'),
      ('materialism-and-empirio-criticism','008-1.png'):('毕尔生物理世界认识模型示意图','adjacent_prose_explains_diagram','本稿省略此处物理世界模型示意图，以下保留原著对模型及其哲学意义的解释。'),
      ('one-step-forward-two-steps-back','028-1.png'):('代表大会A—E各类表决分布图','adjacent_prose_explains_diagram','本稿省略表决图及图例，以下保留作者对A—E各类表决的文字说明。'),
      ('one-step-forward-two-steps-back','028-2.png'):('表决图四集团符号图例','adjacent_prose_explains_diagram',''),
      ('economics-and-politics-of-dictatorship','049.png'):('苏维埃俄国26省粮食生产与消费表','numeric_details_omitted','本稿未收入此处26省粮食生产与消费统计表；完整逐项数值不在本稿中，以下保留作者原有分析。'),
    }
    return policies[(slug,filename)]

class SkillPage(LeninPage):
    def __init__(self,source,sources,slug):
        super().__init__(source,sources)
        self.slug=slug;self.attachments=[];self.omitted=[];self.adjustments=[];self.omitted_figures=[]
        if slug in {'state-and-revolution','imperialism-highest-stage'}:
            title=next(w[1] for w in WORKS if w[0]==slug)
            for heading in list(self.root.select('.title0,.title1')):
                if heading.get_text(strip=True)==title:
                    heading.decompose()
                    self.adjustments.append('来源页重复书名由文件首行标题承载，去除包装性重复标题；保留副标题、注号及原文章节。')
        for im in list(self.root.find_all('img')):
            if urljoin(source['url'],im['src']) in EXCLUDED_ILLUSTRATIONS:
                self.omitted.append(urljoin(source['url'],im['src']));im.decompose()
        if source['url'].endswith('/18/009.htm'):
            heading=next(h for h in self.root.find_all('h3') if re.match(r'^结\s*论',h.get_text(strip=True)))
            self.adjustments.append('第六章页尾另含结论；从独立“结论”标题起移除重复片段，仅保留同版010.htm独立结论页。')
            # A missing </h3> includes the first sentence in that heading.
            cursor=heading
            while cursor is not self.root:
                for node in list(cursor.next_siblings):node.extract()
                cursor=cursor.parent
            heading.extract()
        for node in list(self.root.find_all(['script','style'])):node.decompose()

    def figure_text(self,node):
        url=urljoin(self.source['url'],node['src'])
        role,decision,marker=text_only_policy(self.slug,Path(node['src']).name)
        original=self.sources.get(url,{})
        self.omitted_figures.append({'source':url,'original_path':original.get('path'),'original_sha256':original.get('sha256'),'role':role,'decision':decision,'scope_limit':TEXT_ONLY_LIMITS[self.slug]})
        return ('\n\n> 整理说明：'+marker+'\n\n') if marker else ''

    def render(self,node):
        if getattr(node,'name',None)=='img':return self.figure_text(node)
        return super().render(node)

    def table_html(self,node):
        if getattr(node,'name',None)=='img':
            import html
            return html.escape(self.figure_text(node))
        return super().table_html(node)

def convert(only_slugs=None):
    import yaml
    data=load();sources={r['url']:r for r in data['sources']}
    reviews=json.loads((CHECKS/'source-review.json').read_text(encoding='utf-8'))
    records=[]
    previous={r['slug']:r for r in data.get('lenin_batch',{}).get('works',[])}
    for index,work in enumerate(WORKS):
        slug,title,volume,rels,written,note=work
        review=reviews[slug]
        if review['status']!='source_passed':
            records.append({'slug':slug,'title':title,**review});continue
        if only_slugs is not None and slug not in only_slugs:
            records.append(previous[slug]);continue
        urls=work_urls(work)
        assert review['source_hashes']==[sources[u]['sha256'] for u in urls]
        edition=f'《列宁全集》中文第二版第{volume}卷；MIA文字页，具体印次未标' if volume else ('西安体育学院书目栏标为人民出版社1995年6月《列宁选集》第2卷；正文篇末注明选自《列宁全集》第2版第55卷第305—311页' if slug=='on-the-question-of-dialectics' else '《列宁选集》第4卷中文译文；MIA文字页，具体版次未标')
        meta={'title':title,'authors':['弗拉基米尔·伊里奇·列宁'],'edition':edition,'dates':{'written':written,'first_published':FIRST_PUBLISHED[index]},'source':'；'.join(urls)}
        if slug=='on-the-question-of-dialectics':meta['publisher']='人民出版社'
        if note:meta['text_status']=note
        parts=['# '+title,''];checks=[];attachments=[];all_notes=[];omitted_figures=[]
        for url in urls:
            page=SkillPage(sources[url],sources,slug);body,notes,check=page.convert()
            check.update(omitted_illustrations=page.omitted,intentional_adjustments=page.adjustments,omitted_figures=page.omitted_figures)
            parts.extend([f'<!-- 原页：{url} -->',body,''])
            if notes:all_notes.append((url,notes))
            checks.append(check);attachments.extend(page.attachments);omitted_figures.extend(page.omitted_figures)
        if all_notes:
            parts.extend(['## 原页页末注释',''])
            for url,notes in all_notes:parts.extend(['### '+url.split('/chinese/')[-1],f'来源：{url}','',notes,''])
        body='\n'.join(parts).strip()+'\n'
        assert '\ufffd' not in body
        assert not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]',body)
        if slug in TEXT_ONLY_LIMITS:meta['text_status']=(note+' ' if note else '')+TEXT_ONLY_LIMITS[slug]
        text='---\n'+yaml.safe_dump(meta,allow_unicode=True,sort_keys=False,width=100000)+'---\n\n'+body
        dest=SKILL/'references'/'works'/'lenin'/(slug+'.md');dest.parent.mkdir(parents=True,exist_ok=True)
        if not dest.exists() or dest.read_text(encoding='utf-8')!=text:
            dest.write_text(text,encoding='utf-8',newline='\n')
        record={'slug':slug,'title':title,'status':'accepted','path':dest.relative_to(SKILL).as_posix(),'file_sha256':hashlib.sha256(text.encode()).hexdigest(),'body_sha256':hashlib.sha256(body.encode()).hexdigest(),'body_chars':len(body),'edition':edition,'dates':meta['dates'],'source_review':review,'checks':checks,'attachments':attachments,'omitted_figures':omitted_figures,'limits':[TEXT_ONLY_LIMITS[slug]] if slug in TEXT_ONLY_LIMITS else []}
        records.append(record)
        for url in urls:sources[url]['status']='lenin_source_and_conversion_checked'
        print(json.dumps({'title':title,'status':'accepted','chars':len(body),'attachments':len(attachments)},ensure_ascii=False),flush=True)
    accepted=[r for r in records if r['status']=='accepted']
    corpus_hash=hashlib.sha256('\n'.join(r['path']+' '+r['body_sha256'] for r in sorted(accepted,key=lambda x:x['path'])).encode()).hexdigest()
    files={r['path']:r['file_sha256'] for r in accepted}
    files.update({a['path']:a['sha256'] for r in accepted for a in r['attachments']})
    file_collection_hash=hashlib.sha256('\n'.join(p+' '+h for p,h in sorted(files.items())).encode()).hexdigest()
    manifest={'file_collection_sha256':file_collection_hash,'files':files,'batch':BATCH,'active_source':'marxism-skill/references/works/','works':records,'accepted':len(accepted),'excluded':sum(r['status']=='excluded' for r in records),'deferred':sum(r['status'] not in {'accepted','excluded'} for r in records),'body_collection_sha256':corpus_hash}
    (CHECKS/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    data['lenin_batch']=manifest
    save(data)

def verify():
    import yaml
    manifest=json.loads((CHECKS/'manifest.json').read_text(encoding='utf-8'))
    accepted=[r for r in manifest['works'] if r['status']=='accepted']
    directory=SKILL/'references'/'works'/'lenin'
    assert {p.relative_to(SKILL).as_posix() for p in directory.glob('*.md')}=={r['path'] for r in accepted}
    referenced=set();body_hashes=[];pages=0;tables=0
    for record in accepted:
        path=SKILL/record['path'];raw=path.read_bytes()
        assert b'\r\n' not in raw
        assert hashlib.sha256(raw).hexdigest()==record['file_sha256']
        front,body=raw.decode().split('---\n',2)[1:]
        body=body.lstrip('\n')
        meta=yaml.safe_load(front)
        assert meta['title']==record['title'] and meta['authors']==['弗拉基米尔·伊里奇·列宁']
        assert hashlib.sha256(body.encode()).hexdigest()==record['body_sha256']
        assert '\ufffd' not in body and '中文马克思主义文库' not in body
        assert body.startswith('# '+record['title']+'\n')
        if record['slug'] in {'state-and-revolution','imperialism-highest-stage'}:
            assert not re.search(r'^#{2,6} '+re.escape(record['title'])+r'$',body,re.M)
        assert not re.search(r'<img\b|!\[',body,re.I),'Formal Lenin works are text only'
        images=re.findall(r'!\[[^\]]*\]\(([^)]+)\)',body)
        for relative in images:
            attachment=(path.parent/relative).resolve()
            assert attachment.is_relative_to(directory.resolve()) and attachment.is_file()
            referenced.add(attachment)
        assert len(images)==len(record['attachments'])
        for attachment in record['attachments']:
            p=SKILL/attachment['path'];assert hashlib.sha256(p.read_bytes()).hexdigest()==attachment['sha256']
        for check in record['checks']:
            assert check['all_text_nodes_visited_once']
            source=ROOT/check['source_path'];assert hashlib.sha256(source.read_bytes()).hexdigest()==check['source_sha256']
            pages+=1;tables+=check['tables_preserved_as_html']
        body_hashes.append((record['path'],record['body_sha256']))
    assert {p.resolve() for p in (directory/'assets').rglob('*') if p.is_file()}==referenced
    digest=hashlib.sha256('\n'.join(p+' '+h for p,h in sorted(body_hashes)).encode()).hexdigest()
    assert digest==manifest['body_collection_sha256']
    actual_files={p.relative_to(SKILL).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in directory.rglob('*') if p.is_file()}
    assert actual_files==manifest['files']
    assert hashlib.sha256('\n'.join(p+' '+h for p,h in sorted(actual_files.items())).encode()).hexdigest()==manifest['file_collection_sha256']
    test_text=(CHECKS/'unit-test-results.txt').read_text(encoding='utf-8').strip()
    assert re.search(r'\b[0-9]+ passed\b',test_text) and not re.search(r'\b[0-9]+ failed\b',test_text),'Targeted unit tests must pass'
    result={'status':'passed','accepted_works':len(accepted),'deferred_works':manifest['deferred'],'original_html_pages':pages,'preserved_html_tables':tables,'necessary_image_attachments':len(referenced),'replacement_characters':0,'missing_local_attachments':0,'orphan_attachments':0,'all_original_text_nodes_visited_once':True,'body_collection_sha256':digest,'file_collection_sha256':manifest['file_collection_sha256'],'files':len(actual_files),'checks':['exact file set and body hashes','original source file hashes','LF encoding and no replacement characters','local image targets and hashes','no missing or orphan image attachments','title metadata and duplicate packaging headings'],'unit_tests':test_text.splitlines()[-1]}
    (CHECKS/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['seed','fetch','inspect','convert','verify']);args=parser.parse_args()
    globals()[args.action]()
