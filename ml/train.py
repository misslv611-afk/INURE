"""Train the C-NMC two-class ResNet-18 baseline.

Prepare subject-level, non-overlapping train/val folders before running this script.
The validation split is for model selection; do not use challenge test images here.
"""
import argparse
import json
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader
from torchvision import datasets, models, transforms
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix

CLASSES = ["ALL", "HEM"]
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def evaluate(model, loader, device):
    model.eval()
    targets, predictions = [], []
    with torch.inference_mode():
        for images, labels in loader:
            logits = model(images.to(device))
            predictions.extend(logits.argmax(1).cpu().tolist())
            targets.extend(labels.tolist())
    precision, recall, f1, _ = precision_recall_fscore_support(
        targets, predictions, labels=[0, 1], average="macro", zero_division=0
    )
    return {
        "accuracy": float(accuracy_score(targets, predictions)),
        "macro_precision": float(precision),
        "macro_recall": float(recall),
        "macro_f1": float(f1),
        "confusion_matrix_labels_ALL_HEM": confusion_matrix(targets, predictions, labels=[0, 1]).tolist(),
        "images": len(targets),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--pretrained", action="store_true", help="Use ImageNet weights; requires download on first run.")
    args = parser.parse_args()
    root = Path(args.data_dir)
    train_dir, val_dir = root / "train", root / "val"
    if not train_dir.is_dir() or not val_dir.is_dir():
        raise SystemExit("Expected train/ and val/ folders. Use a subject-level split with no subject overlap.")
    train_tf = transforms.Compose([
        transforms.Resize((224, 224)), transforms.RandomHorizontalFlip(),
        transforms.ToTensor(), transforms.Normalize(MEAN, STD),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((224, 224)), transforms.ToTensor(), transforms.Normalize(MEAN, STD),
    ])
    train = datasets.ImageFolder(train_dir, transform=train_tf)
    val = datasets.ImageFolder(val_dir, transform=eval_tf)
    if train.classes != CLASSES or val.classes != CLASSES:
        raise SystemExit(f"Expected class folders exactly {CLASSES}; got train={train.classes}, val={val.classes}.")
    if not len(train) or not len(val):
        raise SystemExit("Train and validation folders must both contain images.")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    train_loader = DataLoader(train, batch_size=args.batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val, batch_size=args.batch_size, shuffle=False, num_workers=0)
    weights = models.ResNet18_Weights.DEFAULT if args.pretrained else None
    model = models.resnet18(weights=weights)
    model.fc = nn.Linear(model.fc.in_features, 2)
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    loss_fn = nn.CrossEntropyLoss()
    best_f1 = -1.0
    best_state = None
    for epoch in range(args.epochs):
        model.train()
        loss_total, count = 0.0, 0
        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(images), labels)
            loss.backward()
            optimizer.step()
            loss_total += loss.item() * len(labels)
            count += len(labels)
        metrics = evaluate(model, val_loader, device)
        print(f"Epoch {epoch + 1}/{args.epochs} | train_loss={loss_total / max(count, 1):.4f} | val_accuracy={metrics['accuracy']:.4f} | val_macro_f1={metrics['macro_f1']:.4f}")
        if metrics["macro_f1"] > best_f1:
            best_f1 = metrics["macro_f1"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    final_metrics = evaluate(model, val_loader, device)
    output = Path(__file__).resolve().parents[1] / "backend" / "models"
    output.mkdir(parents=True, exist_ok=True)
    torch.save({
        "state_dict": model.cpu().state_dict(), "classes": CLASSES,
        "architecture": "resnet18", "image_size": 224, "mean": MEAN, "std": STD,
        "task": "C-NMC 2019 ALL vs HEM single-cell classification",
    }, output / "cnmc_resnet18.pt")
    report = {
        "task": "C-NMC 2019 ALL vs HEM single-cell classification",
        "architecture": "ResNet-18", "classes": CLASSES,
        "train_images": len(train), "validation_images": len(val),
        "validation_metrics": final_metrics,
        "pretrained_imagenet_initialization": bool(args.pretrained),
        "split_warning": "Metrics are valid only if subjects do not overlap between train and validation. They are not clinical validation.",
    }
    (output / "training_metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
