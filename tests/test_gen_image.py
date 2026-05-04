"""Test generating image via ComfyUI HTTP API"""
import httpx, json, sys, time

base = 'http://127.0.0.1:8188'

try:
    # Step 0: Check connection
    print("Checking ComfyUI connection...")
    r = httpx.get(f'{base}/system_stats', timeout=5)
    d = r.json()
    print(f"Connected: ComfyUI {d['system']['comfyui_version']}")

    # Step 1: Submit workflow
    workflow = {
        '1': {'class_type': 'CheckpointLoaderSimple', 'inputs': {'ckpt_name': 'majicmixRealistic_v7.safetensors'}},
        '2': {'class_type': 'CLIPTextEncode', 'inputs': {
            'text': 'masterpiece, best quality, 1girl, beautiful young woman, long flowing hair, gentle smile, soft natural lighting, photorealistic portrait',
            'clip': ['1', 1]
        }},
        '3': {'class_type': 'CLIPTextEncode', 'inputs': {
            'text': 'worst quality, low quality, bad anatomy',
            'clip': ['1', 1]
        }},
        '4': {'class_type': 'EmptyLatentImage', 'inputs': {'width': 512, 'height': 768, 'batch_size': 1}},
        '5': {'class_type': 'KSampler', 'inputs': {
            'model': ['1', 0], 'positive': ['2', 0], 'negative': ['3', 0],
            'latent_image': ['4', 0], 'seed': 42, 'steps': 20, 'cfg': 7.0,
            'sampler_name': 'euler', 'scheduler': 'normal', 'denoise': 1.0
        }},
        '6': {'class_type': 'VAEDecode', 'inputs': {'samples': ['5', 0], 'vae': ['1', 2]}},
        '7': {'class_type': 'SaveImage', 'inputs': {'images': ['6', 0], 'filename_prefix': 'beauty_test'}}
    }

    print("Submitting workflow...")
    r = httpx.post(f'{base}/prompt', json={'prompt': workflow}, timeout=30)
    result = r.json()
    pid = result.get('prompt_id', '')
    print(f"Prompt ID: {pid}")

    if not pid:
        print(f"Error: {json.dumps(result)[:500]}")
        sys.exit(1)

    # Step 2: Poll for completion
    print("Waiting for generation (RTX 5060 Ti, 20 steps ~30-60s)...")
    for i in range(90):
        time.sleep(2)
        try:
            r = httpx.get(f'{base}/history/{pid}', timeout=10)
            hist = r.json().get(pid, {})
            status = hist.get('status', {})
            s = status.get('status_str', '')
            if s == 'success':
                print("SUCCESS!")
                outputs = hist.get('outputs', {})
                for nid, out in outputs.items():
                    if 'images' in out:
                        for img in out['images']:
                            fname = img.get('filename', '')
                            print(f"  Saved: {fname}")
                sys.exit(0)
            elif s == 'error':
                msgs = status.get('messages', [])
                print(f"ERROR: {msgs}")
                sys.exit(1)
        except Exception as e:
            print(f"  Poll error: {e}")
        if i % 15 == 0 and i > 0:
            print(f"  ... still running ({i*2}s)")

    print("Timeout")
except Exception as e:
    print(f"Exception: {e}")
    import traceback
    traceback.print_exc()
