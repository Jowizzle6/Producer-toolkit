# Producer Toolkit

Producer Toolkit is a beginner-friendly local macOS app for music production prep. It runs in your browser with Streamlit, but everything happens locally on your Mac.

It includes:

- Stem splitting with Demucs
- Riff Key Finder with piano input, number-only guitar tab input, tunings, scale explorer, and next-note maps
- Mix checklist generation
- Settings and setup help

The app is for personal music production workflow. It does not delete original files, and stem exports avoid overwriting by creating numbered folders. When deployed on Streamlit, stem exports can be downloaded as a ZIP file.

## Streamlit Deployment

This project is ready to deploy to Streamlit Community Cloud.

Included deployment files:

- `requirements.txt` installs the Python packages.
- `packages.txt` installs ffmpeg on Streamlit's Linux server.
- `runtime.txt` asks Streamlit to use Python 3.11.
- `.streamlit/config.toml` sets hosted Streamlit options.
- `.gitignore` keeps local virtual environments and audio exports out of GitHub.

### Deploy Steps

1. Create a GitHub repository for this project.
2. Upload or commit these project files:

```text
app.py
requirements.txt
packages.txt
runtime.txt
README.md
.streamlit/config.toml
producer_toolkit/
```

3. Do not upload your local audio exports or test WAV files.
4. Go to Streamlit Community Cloud.
5. Create a new app from your GitHub repository.
6. Set the main file path to:

```text
app.py
```

7. Deploy the app.

### Deployment Notes

Demucs is a heavy machine-learning package. Stem splitting may be slow on a hosted free Streamlit app, and very large files may hit memory or time limits. The Riff Key Finder and Mix Checklist pages are lightweight.

On Streamlit Cloud, you will not be able to open a server output folder in Finder. Use the **Download Stems as ZIP** button after a split finishes.

The deployed app cannot write directly into folders on your Mac. Web browsers
do not allow a remote server to choose arbitrary local folders. Clicking
**Download Stems as ZIP** sends the finished export through your browser,
normally into your Mac's Downloads folder. Your browser may ask where to save it
if "Ask where to save each file before downloading" is enabled.

## macOS Setup

Open Terminal, then follow these steps.

### 1. Install Homebrew

If you do not already have Homebrew:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

After installation, follow any Homebrew instructions printed in Terminal.

### 2. Install ffmpeg

```bash
brew install ffmpeg
```

Check it:

```bash
ffmpeg -version
```

ffmpeg is required for stem splitting MP3, AIFF, AIF, and FLAC files.

### 3. Go to this project folder

```bash
cd "/Users/joelmartinez/Documents/Music Helper"
```

### 4. Create and activate a Python virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 5. Upgrade pip

```bash
python -m pip install --upgrade pip
```

### 6. Install the Python requirements

```bash
pip install -r requirements.txt
```

Demucs may take a few minutes to install because it uses audio and machine-learning packages.

### 7. Run Producer Toolkit

```bash
streamlit run app.py
```

Streamlit will print a local address, usually:

```text
http://localhost:8501
```

Open that address in your browser.

## Stem Splitter

1. Open the **Stem Splitter** page.
2. Drop or browse for an MP3, WAV, AIFF, AIF, or FLAC file.
3. Enter an output folder path.
4. Choose 2-stem or 4-stem separation.
5. Click **Split Stems**.

The app creates a new folder named after the song. If that folder already exists, it creates a numbered folder such as `Song_02`.

Demucs can take a while, especially on longer songs. The first run may also download a Demucs model.

In 2-stem mode, a successful result contains:

```text
vocals.wav
no_vocals.wav
```

The app checks that both files exist, shows their durations and sizes, and
labels the run complete before showing the individual WAV and ZIP downloads.
On Streamlit Community Cloud, a four-minute song may take several minutes to
process and can be limited by the free server's memory or runtime.

## Riff Key Finder

1. Open **Riff Key Finder**.
2. Choose Standard, Drop D, or a custom tuning at the top of **Enter Riff**.
3. Enter a riff with the 12 note buttons, typed note names, or number-only guitar tab rows. The guitar tab rows include Standard, Drop D, and custom tuning options.
4. Check the likely key and alternate scale matches.
5. Use the scale links to jump to **Scale Explorer**, hear the selected scale notes, and see them in a playable guitar area.
6. Open **What's Next**, press note buttons to build a chart, and see selected notes with a green/purple swirl, unselected root notes in green, playable next notes in cyan, and key notes in orange.

## Mix Checklist Generator

1. Open **Mix Checklist Generator**.
2. Choose the style of song.
3. Read the checklist in the app or download it as Markdown.

## Troubleshooting

### Streamlit command not found

Make sure your virtual environment is active:

```bash
source .venv/bin/activate
```

Then run:

```bash
streamlit run app.py
```

### Demucs missing

With your virtual environment active:

```bash
pip install -r requirements.txt
```

Check it:

```bash
demucs --help
```

### ffmpeg missing

Install it with:

```bash
brew install ffmpeg
```

Check it:

```bash
ffmpeg -version
```

### Stem splitting is slow

That is normal. Demucs is doing machine-learning audio separation locally. Long files and 4-stem mode take more time.

## Project Files

```text
app.py
requirements.txt
packages.txt
runtime.txt
README.md
.streamlit/
  config.toml
producer_toolkit/
  audio_tools.py
  checklists.py
  file_utils.py
  key_tempo.py
  riff_key_finder.py
```

## Safety Notes

- Original audio files are not deleted.
- Existing stem output folders and files are not overwritten.
- Stem splitter creates a clean numbered export folder when needed.
