"""Private file export only, no distribution."""
import pypandoc, subprocess, tempfile
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from pathlib import Path

file='thesis-v10'
pypandoc.convert_file(file+'.md','docx',outputfile='base.docx')
d=Document('base.docx')
sec=d.sections[0]
sec.page_height=Inches(11.69)
sec.page_width=Inches(8.27)
sec.top_margin=Inches(.76)
sec.bottom_margin=Inches(.72)
sec.left_margin=sec.right_margin=Inches(.80)
sec.header_distance=Inches(.35)
sec.footer_distance=Inches(.32)
for st in d.styles:
    if st.type!=1: continue
    if st.name in ('Normal','First Paragraph','Body Text','Compact','Block Text','Source Code'):
        st.font.name='Liberation Sans' if st.name!='Source Code' else 'Liberation Mono'
        st.font.size=Pt(10.6 if st.name not in ('Compact','Source Code') else 9.7)
        st.font.color.rgb=RGBColor.from_string('183146')
        st.paragraph_format.line_spacing=1.11
        st.paragraph_format.space_after=Pt(6 if st.name!='Compact' else 3)
        st.paragraph_format.space_before=Pt(0)
    if st.name.startswith('Heading'):
        st.font.name='Liberation Sans'
        main=st.name=='Heading 1'
        st.font.size=Pt(20 if main else 13.5)
        st.font.bold=True
        st.font.color.rgb=RGBColor.from_string('10324A' if main else '006C72')
        st.paragraph_format.space_before=Pt(0 if main else 7)
        st.paragraph_format.space_after=Pt(8 if main else 5)
for k,p in enumerate(d.paragraphs):
    if p.style.name=='Heading 1' and k>0:p.paragraph_format.page_break_before=True
    if p.style.name=='Source Code':p.paragraph_format.line_spacing=1.0
def tag(p,txt):
    r=p.add_run(txt)
    r.font.name='Liberation Sans';r.bold=True
    r.font.size=Pt(8.5)
    r.font.color.rgb=RGBColor.from_string('006970')
tag(sec.header.paragraphs[0],'4D TIME-FOLDING    /    ARGUS                                    RESEARCH THESIS     •     v10')
foot=sec.footer.paragraphs[0]
tag(foot,'PRIVATE WORKING DRAFT      /      24 DEC 2026                                                 ')
fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');foot._p.append(fld)
for idx,t in enumerate(d.tables):
    fracs=[[.15,.46,.39],[.30,.13,.16,.14,.13,.14],[.44,.26,.30],[.46,.23,.31],[.22,.14,.15,.14,.17,.18],[.38,.31,.31],[.37,.17,.19,.27],[.28,.72]][idx]
    assert len(fracs)==len(t.columns),(idx,len(t.columns))
    t.autofit=False
    for col,f in zip(t.columns,fracs):col.width=Inches(6.66*f)
    for j,row in enumerate(t.rows):
        for cell,f in zip(row.cells,fracs):
            cell.width=Inches(6.66*f)
            shade=OxmlElement('w:shd')
            shade.set(qn('w:fill'),'12475C' if not j else ('E6F1F3' if j%2 else 'F3F7F9'))
            cell._tc.get_or_add_tcPr().append(shade)
            for p in cell.paragraphs:
                p.paragraph_format.line_spacing=1.05
                p.paragraph_format.space_before=Pt(3)
                p.paragraph_format.space_after=Pt(3)
                for r in p.runs:
                    r.font.name='Liberation Sans'
                    r.font.size=Pt(9.5 if idx!=7 else 9.8)
                    if j==0:r.bold=True
                    r.font.color.rgb=RGBColor.from_string('FFFFFF' if not j else '183146')
d.core_properties.author='Private research draft'
d.core_properties.title='4D Time-Folding and Argus — v10'
d.save(file+'.docx')
Path('base.docx').unlink()
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['libreoffice','-env:UserInstallation=file://'+tmp,'--headless','--convert-to','pdf',file+'.docx'],check=True)
s=subprocess.check_output(['pdftotext',file+'.pdf','-']).decode()
for j,p in enumerate(s.split('\f')):
    lines=p.strip().splitlines()
    if lines:print(j+1,len(p),lines[4:6],lines[-5:-3])
