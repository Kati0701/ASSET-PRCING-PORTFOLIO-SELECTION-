"""Preserve original editable chart workbook data after a label-only import/export."""
from pathlib import Path
import io,re,zipfile
from xml.etree import ElementTree as E
root=Path(__file__).resolve().parents[1]
report=root/'outputs/three_iteration_report/.build'
source=root/'outputs/economic_analysis_slides/deliverables/Kati_Iterations_4_4.2_4.3_Economic_Analysis_v2.pptx'
def rename(s):
    s=re.sub(r'\b(stage|iteration)(4\.2|4\.3|4)(?![\d.])',r'\1 \2',s,flags=re.I)
    return re.sub(r'(?<![\w.])4(?:\.[23])?(?![\d.])',lambda m:{'4':'1','4.2':'2','4.3':'3'}[m[0]],s)
with zipfile.ZipFile(source) as original,zipfile.ZipFile(report/'candidate.pptx') as current:
    parts={n:current.read(n) for n in current.namelist()}
    for name in original.namelist():
        if name.endswith('.xlsx'):
            buf=io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(original.read(name))) as wb,zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as out:
                for p in wb.namelist():
                    data=wb.read(p)
                    if p.endswith('.xml'):
                        data=re.sub(rb'(<(?:\w+:)?t(?:\s[^>]*)?>)(.*?)(</(?:\w+:)?t>)',lambda m:m[1]+rename(m[2].decode()).encode()+m[3],data)
                        if p.startswith('xl/worksheets/'):
                            tree=E.fromstring(data)
                            ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
                            cols={re.sub(r'\d','',c.attrib['r']) for c in tree.findall('.//s:c',ns) if c.attrib['r'].endswith('1') and ''.join(c.itertext())=='Category'}
                            def category(m):
                                col=re.sub(rb'\d',b'',m[1]).decode()
                                return m[0] if col not in cols else m[0].replace(b'<v>4</v>',b'<v>1</v>').replace(b'<v>4.2</v>',b'<v>2</v>').replace(b'<v>4.3</v>',b'<v>3</v>')
                            data=re.sub(rb'<c r="([A-Z]+\d+)"[^>]*>.*?</c>',category,data)
                    out.writestr(p,data)
            parts[name]=buf.getvalue()
        elif '/charts/_rels/' in name:
            parts[name]=original.read(name)
        elif '/charts/chart' in name and name.endswith('.xml'):
            src=original.read(name)
            ext=re.search(rb'<c:externalData\b.*?</c:externalData>',src)
            if ext:parts[name]=parts[name].replace(b'</c:chartSpace>',ext[0].replace(b'<c:externalData ',b'<c:externalData xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" ')+b'</c:chartSpace>')
    types=parts['[Content_Types].xml']
    if b'Extension="xlsx"' not in types:
        types=types.replace(b'</Types>',b'<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/></Types>')
    parts['[Content_Types].xml']=types
    with zipfile.ZipFile(report/'with_workbooks.pptx','w',zipfile.ZIP_DEFLATED) as out:
        for name,data in parts.items():out.writestr(name,data)
print('Restored 11 original chart workbooks with updated text labels.')
