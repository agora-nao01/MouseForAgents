# Secondary Mouse MCP

Servidor MCP para Linux que controla o cursor real sem movimento aleatorio.
Um cursor azul fica visivel no desktop e acompanha somente os comandos do agente.
O overlay secundario nao acompanha nem responde aos movimentos fisicos do usuario.

## Executar no desktop

```bash
sudo apt install xdotool
python3 secondary_mouse.py --overlay
```

## Copilot

O arquivo `.vscode/mcp.json` registra o servidor MCP `copilot-secondary-mouse`.
Abra o workspace no VS Code com suporte ao MCP e aproxime os arquivos MCP.

Para testes sem interface grafica:

```bash
python3 secondary_mouse.py --headless
```

## Ferramentas MCP

- `mouse_status`
- `mouse_move_to` - `x`, `y`
- `mouse_move_relative` - `x`, `y`
- `mouse_click_at` - `x`, `y`, `button`
- `mouse_lmb`
- `mouse_rmb`
- `mouse_middle`
- `mouse_double_click` - `button`: 1, 2 ou 3
- `mouse_scroll` - `direction`: up/down/left/right, `amount`

