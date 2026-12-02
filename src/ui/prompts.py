"""Perguntas de confirmação localizadas e conservadoras."""

from __future__ import annotations


def ask_confirmation(message: str, default: bool = False) -> bool:
    suffix = "[S/n]" if default else "[s/N]"
    while True:
        try:
            answer = input(f"{message} {suffix}: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return False
        if not answer:
            return default
        if answer in {"s", "sim", "y", "yes"}:
            return True
        if answer in {"n", "nao", "não", "no"}:
            return False
        print("Digite 's' para sim ou 'n' para não.")
