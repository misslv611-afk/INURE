# INURE technical scope

## Product intent
A research and educational prototype for blood-smear microscopy image intake, basic technical image checks, task-specific cell-image classification when compatible weights are installed, and human review recordkeeping.

## Separate model tasks

### C-NMC 2019
- Binary individual-cell image classification: ALL leukemic B-lymphoblast vs HEM normal B-lymphoid precursor.
- Does not represent all white blood cell categories.
- Must follow official dataset terms and subject-level separation requirements.

### BloodMNIST
- Eight-class cell-image classification using the MedMNIST BloodMNIST task.
- Separate labels, data distribution and model from C-NMC.
- Does not imply generalization to all clinical microscopy images.

## Not included
Whole-smear cell detection, segmentation, cell counting, microscope streaming, diagnosis, clinical decision-making, validated electronic signatures, multi-user identity/access management, or clinical-grade reporting.

## Output rules
No prediction is displayed unless the matching compatible checkpoint loads successfully. No model metrics are displayed unless a corresponding generated metrics report exists. Model scores are not clinical probabilities. Human review is stored separately from model output.

## Safety
Research prototype only. No clinical validation or regulatory clearance is claimed. Qualified professionals and established laboratory protocols remain responsible for interpretation.
