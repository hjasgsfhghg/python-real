"""
Created by Taizhou CHEN
Shantou University 
tzchen@stu.edu.cn

训练：
python train.py -data_path [训练数据集路径] 

测试：
python train.py -data_path [测试数据集路径] -model_path [.pth文件储存路径] -test
"""

import argparse
from model.dataset import CustomDataset

from torch.utils.data import random_split, DataLoader

import torch
from model.classifier import GestureClassifier
from tqdm import tqdm


def get_args_parser():
    parser = argparse.ArgumentParser()

    parser.add_argument("-data_path", dest="data_path", default="dataset", type=str)
    parser.add_argument("-lr", dest="lr", default=1e-4, type=float)
    parser.add_argument("-bs", dest="bs", default=16, type=int)
    parser.add_argument("-epoch", dest="epoch", default=10, type=int)
    parser.add_argument("-test", dest="test", default=False, action='store_true')
    parser.add_argument("-model_path", dest="model_path", default="model.pth", type=str)

    return parser.parse_args()


def check_accuracy(data_loader, model, device):
    num_correct = 0
    num_sample = 0
    model.eval()
    with torch.no_grad():
        for X, y in data_loader:
            X, y = X.to(device), y.to(device)
            pred = model(X)
            y_hat = torch.argmax(pred, dim=1)
            num_correct += (y_hat == y).sum()
            num_sample += y.size(0)
    return float(num_correct) / float(num_sample)


def get_device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def train(data_path="dataset", model_path="model.pth", epoch=10, lr=1e-4,
          bs=16, device=None, callback=None):
    if device is None:
        device = get_device()

    dataset = CustomDataset(path=data_path)
    n_train = int(len(dataset) * 0.8)
    train_dataset, val_dataset = random_split(
        dataset, [n_train, len(dataset) - n_train])

    train_loader = DataLoader(dataset=train_dataset, batch_size=bs, shuffle=True)
    val_loader = DataLoader(dataset=val_dataset, batch_size=bs, shuffle=False)

    model = GestureClassifier().to(device)
    optimizer = torch.optim.Adam(params=model.parameters(), lr=lr)
    loss_fn = torch.nn.CrossEntropyLoss()

    for i in range(epoch):
        model.train()
        loss_sum = 0
        for X, y in tqdm(train_loader):
            X, y = X.to(device), y.to(device)
            pred = model(X)
            loss = loss_fn(pred, y)
            loss.backward()
            optimizer.step()
            optimizer.zero_grad()
            loss_sum += loss.item() / len(train_loader)

        acc = check_accuracy(train_loader, model, device)
        val_acc = check_accuracy(val_loader, model, device)
        print(f"Epoch {i+1}/{epoch} loss={loss_sum:.4f} acc={acc:.2%} val={val_acc:.2%}")
        if callback:
            callback(i + 1, epoch, loss_sum, acc, val_acc)

    torch.save(model, model_path)
    return model


def test(data_path="dataset", model_path="model.pth", bs=16, device=None):
    if device is None:
        device = get_device()
    dataset = CustomDataset(path=data_path)
    loader = DataLoader(dataset=dataset, batch_size=bs, shuffle=False)
    model = torch.load(model_path, weights_only=False).to(device)
    acc = check_accuracy(loader, model, device)
    print(f"Accuracy on testing set: {acc}")
    return acc


if __name__ == "__main__":
    args = get_args_parser()
    device = get_device()

    if args.test:
        test(args.data_path, args.model_path, args.bs, device)
    else:
        train(args.data_path, args.model_path, args.epoch, args.lr, args.bs, device)
