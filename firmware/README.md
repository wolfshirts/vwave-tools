# firmware/ (git-ignored)

Put your copy of RYK's firmware here. It is RYK Modular's work, so it isn't committed to this repo.

```
firmware/VWave_V1.25_XRA.uf2      # from rykmodular.bigcartel.com/firmware-updates
python3 scripts/uf2_to_bin.py firmware/VWave_V1.25_XRA.uf2 firmware/vwave.bin
python3 scripts/disasm.py firmware/vwave.bin firmware/vwave.asm   # needs: pip install capstone
```

`tests/test_e2e.py` uses `firmware/vwave.bin` for the editor's firmware check if present, otherwise a stand-in.
