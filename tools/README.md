# Tools

This directory holds external binaries used by CrateSync. The binaries themselves are gitignored.

## sldl (slsk-batchdl)

CrateSync uses [sldl](https://github.com/fiso64/slsk-batchdl) to download tracks from Soulseek.

### Installation

Download the latest release for your platform from:
https://github.com/fiso64/slsk-batchdl/releases

Place the binary in this directory:

```bash
# macOS (Apple Silicon)
cp ~/Downloads/sldl tools/sldl
chmod +x tools/sldl

# Or install via .NET
dotnet tool install --global sldl
```

### Verify

```bash
./tools/sldl --help
```
