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

    parser.add_argument("-data_path", 
                        dest="data_path",
                        default="dataset",
                        type=str,
                        help="Path to the training data")
    parser.add_argument("-lr", 
                        dest="lr",
                        default=1e-4,
                        type=float,
                        help="Learning rate for the training process")
    parser.add_argument("-bs", 
                        dest="bs",
                        default=16,
                        type=int,
                        help="Batch size")
    parser.add_argument("-epoch", 
                        dest="epoch",
                        default=10,
                        type=int,
                        help="Number of epoch")
    parser.add_argument("-test", 
                        dest="test",
                        default=False,
                        action='store_true',
                        help="Enable testing mode")
    parser.add_argument("-model_path", 
                        dest="model_path",
                        default="model.pth",
                        type=str,
                        help="The model file to save or load")

    return parser.parse_args()


def train_one_model(train_dataloader, val_dataloader, device, args, callback=None):
    """训练一个模型并返回。callback(epoch, total, loss, acc, val_acc) 可选，供 presenter 推进度条。"""

    model = GestureClassifier().to(device)
    optimizer = torch.optim.Adam(params=model.parameters(), lr=args.lr)

    loss_fn = torch.nn.CrossEntropyLoss()
    for epoch in range(args.epoch):
        print(f"Epoch {epoch+1}/{args.epoch}...")

        train_loss_sum = 0

        for batch_idx, (X, y) in tqdm(enumerate(train_dataloader), 
                                      total=len(train_dataloader)):
            X, y = X.to(device), y.to(device)

            # forward
            pred = model(X)
            loss = loss_fn(pred, y)

            # backward
            loss.backward()
            optimizer.step()
            optimizer.zero_grad()

            train_loss_sum += loss.item() / len(train_dataloader)

        acc = check_accuracy(train_dataloader, model=model, device=device)
        val_acc = check_accuracy(val_dataloader, model=model, device=device)
        print(f"Loss: {train_loss_sum}")
        print(f"Accuracy on training set: {acc}")
        print(f"Accuracy on validation set: {val_acc}")

        if callback:
            callback(epoch + 1, args.epoch, train_loss_sum, acc, val_acc)

    return model
        
def check_accuracy(data_loader, model, device):
    num_correct = 0
    num_sample = 0
    model.eval()
    with torch.no_grad():
        for _, (X, y) in enumerate(data_loader):
            X, y = X.to(device), y.to(device)

            # forward
            pred = model(X)
            y_hat = torch.argmax(pred, dim=1)

            # y_hat =   [1, 1, 0, 0, 1]
            # y =       [0, 1, 1, 0, 1]
            num_correct += (y_hat == y).sum()
            num_sample += pred.shape[0]

    return float(num_correct) / float(num_sample)


def train(data_path="dataset", model_path="model.pth", epoch=10, lr=1e-4,
          bs=16, device=None, callback=None):
    """供 presenter 调用的训练入口：读数据→划分→训练→保存。返回模型。"""
    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')

    dataset = CustomDataset(path=data_path)
    if len(dataset) < 2:
        raise ValueError(f"训练数据不足，只有 {len(dataset)} 张")

    train_dataset, val_dataset = random_split(dataset,
        [int(len(dataset) * 0.8), len(dataset) - int(len(dataset) * 0.8)])

    train_dataloader = DataLoader(dataset=train_dataset, batch_size=bs,
                                  shuffle=True, num_workers=0)
    val_dataloader = DataLoader(dataset=val_dataset, batch_size=bs,
                                shuffle=False, num_workers=0)

    args = argparse.Namespace(lr=lr, epoch=epoch)

    model = train_one_model(train_dataloader, val_dataloader, device, args, callback)
    torch.save(model, model_path)
    print(f"Model saved to {model_path}")
    return model


def test(data_path="dataset", model_path="model.pth", bs=16, device=None):
    """供 presenter 调用的测试入口。返回准确率。"""
    device = device or torch.device('cuda' if torch.cuda.is_available() else 'cpu')

    dataset = CustomDataset(path=data_path)
    if len(dataset) == 0:
        raise ValueError("测试集为空")

    dataloader = DataLoader(dataset=dataset, batch_size=bs,
                            shuffle=False, num_workers=0)
    model = torch.load(model_path, weights_only=False).to(device)
    acc = check_accuracy(data_loader=dataloader, model=model, device=device)
    print(f"Accuracy on testing set: {acc}")
    return acc


if __name__ == "__main__":
    args = get_args_parser()

    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    # device = torch.device('mps' if torch.backends.mps.is_available() else 'cpu')

    if args.test:
        test(data_path=args.data_path, model_path=args.model_path,
             bs=args.bs, device=device)
    else:
        train(data_path=args.data_path, model_path=args.model_path,
              epoch=args.epoch, lr=args.lr, bs=args.bs, device=device)
