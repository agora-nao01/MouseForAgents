# Secondary Mouse MCP

Servidor MCP para Linux que controla o cursor real sem movimento aleatorio.
O movimento e as acoes acontecem somente quando uma ferramenta MCP e chamada.

## Executar o servidor MCP

```bash
sudo apt install xdotool
python3 secondary_mouse.py
```

## Executar com ponte para GitHub Pages

```bash
python3 secondary_mouse.py --bridge
```

A ponte HTTP local aceita chamadas em `http://127.0.0.1:8765`.

## Ferramentas MCP

- `mouse_status`
- `mouse_move_to` - `x`, `y`
- `mouse_move_relative` - `x`, `y`
- `mouse_lmb`
- `mouse_rmb`
- `mouse_middle`
- `mouse_double_click` - `button`: 1, 2 ou 3
- `mouse_scroll` - `direction`: up/down/left/right, `amount`

## GitHub Pages

O conteudo em `docs/` usa a ponte local e pode ser publicado pela Actions.
O repositorio deve estar conectado ao GitHub e usar `main` como branch principal.
