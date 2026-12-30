import sys
from pathlib import Path
from ultralytics import YOLO

DATA = "dataset/data.yaml"                        # your dataset in YOLO format
BEST = Path(__file__).parent / "pothole_best.pt"  # trained model is copied here


def train():
    model = YOLO("yolo26n.pt")                    # downloads on first run
    model.train(data=DATA, epochs=100, imgsz=640, batch=16,
                device=0, patience=20)
    BEST.write_bytes(Path(model.trainer.best).read_bytes())

    m = YOLO(BEST).val(data=DATA)
    print(f"mAP50 {m.box.map50:.3f} | mAP50-95 {m.box.map:.3f} | recall {m.box.mr:.3f}")


def detect(source):
    model = YOLO(BEST)
    for r in model.predict(source, stream=True, conf=0.4, show=True):
        for box in r.boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            print(f"{r.names[int(box.cls)]} {float(box.conf):.2f} at {x1},{y1},{x2},{y2}")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "detect"
    if mode == "train":
        train()
    else:
        detect(sys.argv[2] if len(sys.argv) > 2 else 0)