#!/bin/bash
# Starts the DeepStream container with GPU, WSL video libraries and the project mounted at /workspace
sudo service docker start
sudo docker rm -f ds 2>/dev/null
sudo docker run -it --rm --name=ds --net=host --gpus all \
  -e NVIDIA_DRIVER_CAPABILITIES=all -e CUDA_CACHE_DISABLE=0 \
  -v /usr/lib/wsl/lib/libnvcuvid.so.1:/usr/lib/x86_64-linux-gnu/libnvcuvid.so.1:ro \
  -v /usr/lib/wsl/lib/libnvidia-encode.so.1:/usr/lib/x86_64-linux-gnu/libnvidia-encode.so.1:ro \
  -v /mnt/d/Real-Time-Vehicle-Analytics-Pipeline:/workspace \
  ds-vehicle