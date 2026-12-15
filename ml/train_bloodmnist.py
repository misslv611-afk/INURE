"""Train an eight-class BloodMNIST baseline using official MedMNIST splits."""
import argparse
import json
from pathlib import Path

import medmnist
import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import models, transforms
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix

MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def evaluate(model, loader, device, class_names):
    model.eval()
    ys, ps = [], []
    with torch.inference_mode():
        for x, y in loader:
            logits = model(x.to(device))
            ps.extend(logits.argmax(1).cpu().tolist())
            ys.extend(y.view(-1).tolist())
    precision, recall, f1, _ = precision_recall_fscore_support(ys, ps, average="macro", zero_division=0)
    return {
        "accuracy": float(accuracy_score(ys, ps)),
        "macro_precision": float(precision),
        "macro_recall": float(recall),
        "macro_f1": float(f1),
        "confusion_matrix": confusion_matrix(ys, ps, labels=list(range(len(class_names)))).tolist(),
        "images": len(ys),
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data-dir", default=str(Path(__file__).resolve().parent / "data" / "bloodmnist"))
    p.add_argument("--epochs", type=int, default=8)
    p.add_argument("--batch-size", type=int, default=64)
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--pretrained", action="store_true")
    a = p.parse_args()
    info = medmnist.INFO["bloodmnist"]
    class_names = [info["label"][str(i)] for i in range(len(info["label"]))]
    train_tf = transforms.Compose([
        transforms.Resize((224, 224)), transforms.RandomHorizontalFlip(),
        transforms.ToTensor(), transforms.Normalize(MEAN, STD),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((224, 224)), transforms.ToTensor(), transforms.Normalize(MEAN, STD),
    ])
    DataClass = getattr(medmnist, info["python_class"])
    root = Path(a.data_dir)
    train = DataClass(split="train", root=str(root), download=False, transform=train_tf, as_rgb=True)
    val = DataClass(split="val", root=str(root), download=False, transform=eval_tf, as_rgb=True)
    test = DataClass(split="test", root=str(root), download=False, transform=eval_tf, as_rgb=True)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    tl = DataLoader(train, batch_size=a.batch_size, shuffle=True, num_workers=0)
    vl = DataLoader(val, batch_size=a.batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test, batch_size=a.batch_size, shuffle=False, num_workers=0)
    weights = models.ResNet18_Weights.DEFAULT if a.pretrained else None
    model = models.resnet18(weights=weights)
    model.fc = nn.Linear(model.fc.in_features, len(class_names))
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=a.lr)
    loss_fn = nn.CrossEntropyLoss()
    best_f1, best_state = -1.0, None
    for epoch in range(a.epochs):
        model.train()
        for x, y in tl:
            x, y = x.to(device), y.view(-1).long().to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(x), y)
            loss.backward()
            optimizer.step()
        metrics = evaluate(model, vl, device, class_names)
        print(f"Epoch {epoch + 1}/{a.epochs} | val_accuracy={metrics['accuracy']:.4f} | val_macro_f1={metrics['macro_f1']:.4f}")
        if metrics["macro_f1"] > best_f1:
            best_f1 = metrics["macro_f1"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    test_metrics = evaluate(model, test_loader, device, class_names)
    output = Path(__file__).resolve().parents[1] / "backend" / "models"
    output.mkdir(parents=True, exist_ok=True)
    torch.save({
        "state_dict": model.cpu().state_dict(), "classes": class_names,
        "architecture": "resnet18", "image_size": 224, "mean": MEAN, "std": STD,
        "task": "BloodMNIST eight-class cell image classification",
    }, output / "wbc_classifier.pt")
    report = {
        "task": "BloodMNIST eight-class image classification", "architecture": "ResNet-18",
        "classes": class_names, "train_images": len(train), "validation_images": len(val),
        "test_images": len(test), "test_metrics": test_metrics,
        "pretrained_imagenet_initialization": bool(a.pretrained),
        "note": "Metrics are from the official MedMNIST test split. They are not clinical validation and do not establish performance on other microscopes or cohorts.",
    }
    (output / "bloodmnist_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
