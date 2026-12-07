from pathlib import Path
from PIL import Image
import pytest
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import document_archive as archive

def test_process_image_rotates_crops_and_enhances(tmp_path):
    source=tmp_path/"source.png"
    Image.new("RGB",(120,80),(180,180,180)).save(source)
    target=tmp_path/"processed.pdf"
    result=archive.process_image(source,target,rotate=90,crop=(5,5,70,50),brightness=1.1,contrast=1.2,sharpness=1.1,dpi=200)
    assert target.exists() and target.stat().st_size>0
    assert (result["width"],result["height"])==(45,65)
    assert result["dpi"]==200

def test_invalid_crop_rejected(tmp_path):
    source=tmp_path/"source.png"; Image.new("RGB",(20,20)).save(source)
    with pytest.raises(ValueError): archive.process_image(source,tmp_path/"x.jpg",crop=(10,10,2,2))

def test_images_to_pdf_multi_page(tmp_path):
    paths=[]
    for i in range(2):
        p=tmp_path/f"{i}.png"; Image.new("RGB",(40,60),(i*100,0,0)).save(p); paths.append(p)
    out=tmp_path/"bundle.pdf"
    archive.images_to_pdf(paths,out)
    assert out.exists() and out.stat().st_size>100
