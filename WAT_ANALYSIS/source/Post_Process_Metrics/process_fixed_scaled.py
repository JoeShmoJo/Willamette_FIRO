"""Archive FXFIRO, SCFIRO and NOFIRO in a fresh WAT_ANALYSIS source copy."""

import os

if __name__ == "__main__":
    # The builder and its hydrograph subprocess inherit the same selection.
    os.environ["WAT_ALLOCATION_SET"] = "fixed-scaled"
    from archive_wat_analysis import main
    main()
