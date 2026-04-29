# Unity MCP Tools Guide

Source: mcp-unity official documentation

## manage_gameobject — Create/Modify GameObjects

- action: "create" — pass name, components, parent
- **Root objects: do NOT pass parent parameter** (do not pass empty string "")
- Child objects: set parent to the parent object's name
- save_as_prefab: true saves as prefab simultaneously

Example — create root Canvas:
```
action: create
name: "DialogueCanvas"
components: [Canvas, CanvasScaler, GraphicRaycaster]
// do NOT pass parent
```

Example — create child object:
```
action: create
name: "ChatScrollView"
parent: "DialogueCanvas"
components: [ScrollRect, Image, Mask]
```

## manage_components — Add/Configure Components

- action: "add" — add component to existing GameObject
- action: "set_property" — set component property value

## manage_prefabs — Prefab Operations

- action: "create_from_gameobject" — save scene object as prefab
- Requires: source_gameobject and prefab_path parameters

Example:
```
action: create_from_gameobject
source_gameobject: "DialogueCanvas"
prefab_path: "Assets/Prefabs/UI/DialogueCanvas.prefab"
```

## manage_ui — UI Toolkit ONLY

**This tool ONLY supports UI Toolkit files (.uxml / .uss).**

- Does NOT support traditional Canvas/UGUI
- Does NOT accept .prefab paths
- Do NOT use this tool to create Canvas, ScrollRect, Button, etc.

## Key Rules

1. Never pass parent="" (empty string) to manage_gameobject — omit the parameter entirely for root objects
2. Never pass .prefab path to manage_ui — it will be rejected
3. Create prefabs via manage_prefabs create_from_gameobject, not via manage_ui
4. Use manage_components to configure component properties after creating GameObjects
