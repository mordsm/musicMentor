@echo off
title Music Mentor - Permanent Cloudflare Gateway
cd /d c:\workspace\musicMentor
echo Starting Music Mentor (port 8085) + Permanent Cloudflare Gateway...
echo Permanent URL: https://music-mentor.chef-mind.workers.dev/
c:\workspace\musicMentor\.venv\Scripts\python.exe c:\workspace\musicMentor\tools\cloudflare_keepalive.py --watch
