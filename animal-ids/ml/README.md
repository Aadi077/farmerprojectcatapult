# Animal IDS — custom YOLO training

Train YOLOv8 weights for species that are not in the default COCO set (for example deer or fox).

## YOLO dataset layout

Organize data in YOLO format:

```
dataset/
  data.yaml
  images/
    train/
      img001.jpg
    val/
      img002.jpg
  labels/
    train/
      img001.txt
    val/
      img002.txt
```

Each `.txt` label file has one row per object:

```
class_id center_x center_y width height
```

All coordinates are **normalized** to `[0, 1]` relative to image width and height.

### `data.yaml` example

```yaml
path: /absolute/path/to/dataset
train: images/train
val: images/val
nc: 3
names:
  0: deer
  1: fox
  2: coyote
```

## Commands

Install dependencies (from `ml/`):

```bash
pip install -r requirements.txt
```

Smoke-test the pipeline:

```bash
python train_animal_model.py --demo
```

Train on your data:

```bash
python train_animal_model.py --data path/to/data.yaml --epochs 50 --imgsz 640 --output runs/train
```

After training, point the backend `YOLO_WEIGHTS` environment variable at `best.pt` (printed at the end of the run).
