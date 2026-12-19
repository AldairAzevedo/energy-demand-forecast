FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# O volume nomeado herda o dono desta pasta; sem ela, o Docker a criaria como root.
USER vscode
RUN mkdir -p /home/vscode/.vscode-server/data/User
USER root
