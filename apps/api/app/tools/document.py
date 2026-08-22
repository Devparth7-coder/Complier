import csv,hashlib,io
from pathlib import Path
from pypdf import PdfReader
from docx import Document
from PIL import Image
class DocumentError(ValueError):pass
def sha256(data:bytes):return hashlib.sha256(data).hexdigest()
def extract(name:str,data:bytes)->dict:
    ext=Path(name).suffix.lower()
    if ext=='.pdf':
        reader=PdfReader(io.BytesIO(data));text='\n'.join(p.extract_text() or '' for p in reader.pages);meta={'pages':len(reader.pages)}
    elif ext=='.docx':
        doc=Document(io.BytesIO(data));text='\n'.join(p.text for p in doc.paragraphs);meta={'paragraphs':len(doc.paragraphs)}
    elif ext=='.csv':
        text=data.decode('utf-8-sig');rows=list(csv.reader(io.StringIO(text)));meta={'rows':len(rows),'columns':len(rows[0]) if rows else 0}
    elif ext in {'.txt','.md','.json'}:text=data.decode('utf-8');meta={}
    elif ext in {'.png','.jpg','.jpeg','.webp'}:
        im=Image.open(io.BytesIO(data));text='';meta={'width':im.width,'height':im.height,'mode':im.mode,'requires_vision':True}
    else:raise DocumentError(f'Unsupported extension: {ext}')
    return {'text':text,'metadata':meta,'hash':sha256(data),'mime_extension':ext}
def chunks(text:str,size=900,overlap=120):
    if not text.strip():return []
    out=[];start=0
    while start<len(text):out.append(text[start:start+size]);start+=size-overlap
    return out
