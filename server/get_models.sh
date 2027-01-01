#!/bin/sh
# Downloads the models (about 280 MB) and the public test clips. Run one time, from any folder.
set -e
cd "$(dirname "$0")"
mkdir -p models/buffalo_l tests/media
pad=https://github.com/yakhyo/face-anti-spoofing/releases/download/weights
curl -fL -o models/MiniFASNetV2.onnx $pad/MiniFASNetV2.onnx
curl -fL -o models/MiniFASNetV1SE.onnx $pad/MiniFASNetV1SE.onnx
(cd models && shasum -a 256 -c - <<'S'
b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907  MiniFASNetV2.onnx
ebab7f90c7833fbccd46d3a555410e78d969db5438e169b6524be444862b3676  MiniFASNetV1SE.onnx
S
)
curl -fL -o models/buffalo_l.zip https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
unzip -o models/buffalo_l.zip -d models/buffalo_l
rm models/buffalo_l.zip
for f in image_T1 image_F1 image_F2; do
  curl -fL -o tests/media/$f.jpg https://raw.githubusercontent.com/minivision-ai/Silent-Face-Anti-Spoofing/master/images/sample/$f.jpg
done
for f in male female; do
  curl -fL -o tests/media/head-pose-face-detection-$f.mp4 https://raw.githubusercontent.com/intel-iot-devkit/sample-videos/master/head-pose-face-detection-$f.mp4
done
