# Hebrew TTS (draft route): reproduction manifest
Binaries are NOT committed. Recreate:
- venv: python3 -m venv /opt/wa-tts-venv ; pip install piper-tts==1.8.0 huggingface_hub==2.5.0 (onnxruntime 1.32.0, numpy 2.5.5 pulled in)
- model: huggingface.co/thewh1teagle/piper-he-noa, revision 23f8e06909e9a1e562a50f99df63e3785451379a
  - he_IL-noa-medium.onnx  sha256 83b18c0b8fad6ac00fcea5c5bdf3c1fdbec182f9eadad9f97bc423ab4e22be7d (77056101 bytes)
  - he_IL-noa-medium.onnx.json  sha256 109a7a2a0739061510f318d987e81c27ba81ca57c9303444298f712f71b1082c
  - install dir /opt/wa-tts-models (outside git)
- license: CC BY 4.0. REQUIRED attribution wherever audio from this voice is published or delivered: "Voice: Piper Hebrew noa (thewh1teagle/piper-he-noa), CC BY 4.0, https://huggingface.co/thewh1teagle/piper-he-noa". Attribution is not yet wired into any output; do not ship this voice as a final until it is.
- status: free DRAFT only; not human-listened; whisper round trip had ~4/23 words off.
# Renderer venv
python3 -m venv /opt/wa-render-venv ; pip install -r requirements-render.txt  (Pillow 11.3.0 with raqm/fribidi/harfbuzz)
