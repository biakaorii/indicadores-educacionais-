"""Mostra as primeiras e últimas linhas de uma planilha para entender o layout."""
import sys

import pandas as pd

caminho = sys.argv[1]
# header=None: lê tudo como dado, sem adivinhar onde está o cabeçalho
df = pd.read_excel(caminho, header=None, dtype=str)

print(f"Tamanho: {df.shape[0]} linhas x {df.shape[1]} colunas\n")
print("=== 12 primeiras linhas (10 primeiras colunas) ===")
print(df.iloc[:12, :10].to_string())
print("\n=== 4 últimas linhas (6 primeiras colunas) ===")
print(df.iloc[-4:, :6].to_string())
