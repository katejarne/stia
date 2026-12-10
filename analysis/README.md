# Exploratory analysis of the joint emotion-image database

`emotion_images_analysis.ipynb` is a Jupyter notebook that explores `emotion_images.db`, a SQLite database that combines four affective-image datasets (4,609 images in total):

| Dataset | Images | Paper | Original data |
|---|---|---|---|
| **GAPED**: Geneva Affective PicturE Database | 730 | Dan-Glauser & Scherer (2011), *Behavior Research Methods*, 43(2), 468–477. [doi:10.3758/s13428-011-0064-1](https://doi.org/10.3758/s13428-011-0064-1) | [University of Geneva, CISA](https://www.unige.ch/cisa/research/materials-and-online-research/research-material) |
| **OASIS**: Open Affective Standardized Image Set | 900 | Kurdi, Lozano & Banaji (2017), *Behavior Research Methods*, 49(2), 457–470. [doi:10.3758/s13428-016-0715-3](https://doi.org/10.3758/s13428-016-0715-3) | [benedekkurdi.com](http://www.benedekkurdi.com/#oasis) · ratings on [OSF](https://osf.io/6pnd7) |
| **EMOd**: EMOtional attention dataset | 1,019 | Fan et al. (2018), “Emotional Attention: A Study of Image Sentiment and Visual Attention”, *CVPR 2018*, 7521–7531. [doi:10.1109/CVPR.2018.00785](https://doi.org/10.1109/CVPR.2018.00785) | [GitHub: Fanshaojing/emotionalattention](https://github.com/Fanshaojing/emotionalattention) |
| **EEmo-Bench** (single-image part) | 1,960 | Gao et al. (2025), *ACM Multimedia (MM ’25)*, 7064–7073. [doi:10.1145/3746027.3755777](https://doi.org/10.1145/3746027.3755777) · preprint [arXiv:2504.16405](https://arxiv.org/abs/2504.16405) | [Hugging Face: Workerred/EEmo-Bench_single](https://huggingface.co/datasets/Workerred/EEmo-Bench_single) · [GitHub](https://github.com/workerred/EEmo-Bench) |

EMOd's 321 IAPS pictures are not distributed with the dataset (their ratings, fixations and objects are in the database, but not the image files).

This notebook was created as a part of the final project for the Applied AI course of the master's programme (MDMC) 2026.

## Requirements

- Python 3.9 or newer
- `numpy`, `pandas`, `scipy`, `matplotlib` (the notebook installs any that are missing)
- The database file `emotion_images.db`, placed **in the same folder as the notebook**

The notebook runs both locally (Jupyter, VS Code) and in **Google Colab**. In Colab, if the database is not found, the notebook asks you to upload it.

## How to run

1. Put `emotion_images.db` next to `emotion_images_analysis.ipynb`.
2. Open the notebook and run all cells (*Run all*). It takes well under a minute.

Importantly: the database is opened read-only, so the notebook never modifies it.

## What it does

**General plots from the normalised values.** Every rating in the database has a `mean_normalised` value in the range of [0, 1], where higher always means more positive, more aroused or more dominant, whatever the original scale (0–100, 1–7, 1–9 or 0–1). The notebook reads these values with a single SQL query and plots all four datasets in a shared valence × arousal space, with approximate affective regions labelled. It also compares the datasets' distributions, how much of the affective space each one covers and the shape of the valence–arousal relationship.

**Short analyses of each dataset:**

- **GAPED:** valence and arousal by content category; moral vs legal/social norm ratings.
- **OASIS:** differences between female and male raters.
- **EMOd:** correlation of emotions and image attributes with valence, arousal and dominance; eye-tracking fixations on negative, neutral and positive objects.
- **EEmo-Bench:** dominant emotion by content category; agreement between the benchmark's answers and the continuous ratings.

**Cross-dataset analyses:** coverage of affective regions, the same content category across datasets, rater disagreement, and duplicate images detected by file hash.

## Outputs

- All tables and figures inline in the notebook.
- `figures/`: the 10 figures as PNG files (200 dpi).
- `harmonised_valence_arousal.csv`: one row per image with its dataset, category and normalised valence, arousal and dominance.

## Credits and licence

The notebook was created with the help of **Claude** (Anthropic).

The notebook and its outputs are released under the [Creative Commons Attribution 4.0 International licence (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).

The licence covers this notebook only. The images and ratings belong to the original datasets, each with its own terms of use.
