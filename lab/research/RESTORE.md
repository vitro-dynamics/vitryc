# Optional historical data · c83ba63

All source code, study reports and the fixtures for building Neural Lab are included. The separate private archive contains 2,847 historical data files. You do not need it for Core, Studio or Neural Lab. Restore it for full historical replay (including the 15A invoice audit), archive checks and older data links.

Save the data ZIP in Downloads. From the extracted Vitryc folder on Mac, compare the checksum, then extract without overwriting existing files:

```sh
shasum -a 256 "$HOME/Downloads/Vitryc-research-data-c83ba63.zip"
# Expected: 4136fe184d3bf768cd7427ad20879f9b2d4452d19b7792c9ea6f11248455b938
unzip -n "$HOME/Downloads/Vitryc-research-data-c83ba63.zip"
```

Restored files are ignored by Git. Keep this repository and the data private.
