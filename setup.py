"""Setup script for CrateSync."""

from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

with open("requirements.txt", "r", encoding="utf-8") as fh:
    requirements = [line.strip() for line in fh if line.strip() and not line.startswith("#")]

setup(
    name="cratesync",
    version="0.1.0",
    author="CrateSync Team",
    description="Automated DJ Library Downloader - Downloads high-quality tracks from Spotify/Beatport via Soulseek",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/cratesync",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: End Users/Desktop",
        "Topic :: Multimedia :: Sound/Audio",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    entry_points={
        "console_scripts": [
            "cratesync=cratesync.cli:main",
        ],
    },
    include_package_data=True,
    package_data={
        "cratesync": ["*.yaml"],
    },
)

