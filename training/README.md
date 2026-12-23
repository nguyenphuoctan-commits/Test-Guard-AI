# Training the 1.2 review models

Data and attribution: Rimsha Majeed et al., [ExamCheating_MultiV, Kaggle v2](https://www.kaggle.com/datasets/rimmajeed/examcheating-multiv-video-based-dataset), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Annotations and model exports derived from these clips are provided with the same attribution and license. The [Ultralytics YOLO11n pose model](https://github.com/ultralytics/ultralytics) is used as a frozen feature extractor under Ultralytics licensing. It is downloaded separately and verified against the hash in config.py.

Use Python 3.11, FFmpeg 7.1.5, the application packages, PyTorch 2.7.1, ultralytics 8.3.253 and scikit-learn 1.9.1 for training. Provide extracted Kaggle files under V3/V3, V4/V4 and V5/V5. Use an empty local cache directory for each run.

    python training/prepare.py /path/to/dataset /path/to/cache
    python training/fit.py /path/to/cache

Annotation ranges in fit.py refer to one-based keyframe numbers, not video timestamps. Coordinates are training annotations only. Check keyframe extraction when changing decoder versions. The training set has 994 seat observations from 40 clips, doubled by horizontal mirroring. Two ExtraTrees classifiers learn from upper-body landmarks and grayscale patches near the wrists and desk. Exported forests contain numerical arrays only. Retraining replaces assets/action.npz and assets/phone.npz. No retraining of YOLO weights or the legacy model is implied.

The 132 validation observations come from nine other clips. Validation was used to set review thresholds. See validation.txt for the frame-level confusion matrix before temporal filtering. The 15 test clips are excluded by source ID. Test Guard Demo 2.1 shares a camera and participants with training clips. Results do not establish performance in new classrooms. Samples in the same clip are correlated. Labels are manual estimates and the signal class has only four validation examples.

Review requires human judgment. Gestures, posture and paper handling can all be legitimate. The paired exchange check combines wrist proximity, extension and a bright region between hands. It cannot read paper or establish intent. Small or occluded objects may be missed. Use a fixed camera. A seat ID can follow a new occupant or split after a cut. Never treat it as proof of identity.
