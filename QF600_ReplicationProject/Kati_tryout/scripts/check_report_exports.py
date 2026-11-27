from pathlib import Path
import re,json,hashlib
from PIL import Image
root=Path(__file__).resolve().parents[1]
p=root/'outputs/three_iteration_report'
for f in [p/'dashboard.html',root/'scripts/three_iteration_dashboard.html']:
    text=f.read_text(encoding='utf-8')
    text=re.sub(r' · <a href="(?:six_iteration_images|all_updated_materials)\.zip">.*?</a>','',text)
    f.write_text(text,encoding='utf-8')
manifest=json.loads((p/'provenance.json').read_text())
assert all(hashlib.sha256((root/k).read_bytes()).hexdigest()==v for k,v in manifest['sources'].items())
images=list((p/'images').glob('*.png'));assert len(images)==6
for f in images:Image.open(f).verify()
assert (p/'slides/Kati_Iterations_1_2_3_Economic_Analysis.pptx').is_file()
print('PASS: six valid PNGs, final slides, unchanged source results.')
