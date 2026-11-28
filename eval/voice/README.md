# Voice test set

Record each sentence on a phone, as an owner would say it at the counter, then convert:

```
ffmpeg -i ramesh-500.m4a -ar 16000 -ac 1 -sample_fmt s16 ramesh-500.wav
```

List the clips in `cases.csv` (see `cases.example.csv`) and run, with the server running:

```
python -m scripts.bench_voice eval/voice/cases.csv
python -m scripts.bench_voice eval/voice/cases.csv --noise eval/voice/shop-noise.wav --snr 5
```

Record about a minute of real shop noise (customers, traffic, a pressure cooker) as
`shop-noise.wav` for the noisy-counter run. Use made-up names only, never real customers.
The WAV files are not committed (`.gitignore`); keep them on your own drive.
