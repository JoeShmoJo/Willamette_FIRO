"""
Potential plots for the December 2026 steering committee meeting
Showing results for the "Dry 5" years to show potential FIRO benefits

Ryan Cahill
2026-12-14

"""

import pandas as pd
import numpy as np
import pickle
from scipy import interpolate
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator, AutoMinorLocator, FixedLocator, LinearLocator, FormatStrFormatter, PercentFormatter, FuncFormatter, NullFormatter
from scipy.stats import norm
import datetime
import io
from pptx import Presentation
from pptx.util import Inches
from datetime import timedelta

# Resolve shared inputs and local outputs independently of the working directory.
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = PROJECT_ROOT.parent
SHARED_DATA = REPOSITORY_ROOT / "shared"
OUTPUT_DIRECTORY = PROJECT_ROOT / "outputs"
OUTPUT_DIRECTORY.mkdir(parents=True, exist_ok=True)
MODULE_PATH = str(SHARED_DATA / "modules")
if MODULE_PATH not in sys.path:
    sys.path.insert(0, MODULE_PATH)

from Utils_Plots import xAxisSeasonal
from ProbabilityDistributions import LP3Dist, ppfLP3, cdfLP3
from Utils_Datetime import getDate2001, getWillYr
from WCD_Cartoon_Plots import cartoonWCD, elevToStor

##############################################################################
#USER INPUTS

# This historical figure uses OSFIRO and a fixed 37.2 KAF annotation.
# Supply the original runs explicitly to avoid mislabeling current alternatives.
import os
if not os.getenv("OSFIRO_RUNS"):
    raise SystemExit("Set OSFIRO_RUNS to the historical OSFIRO runs directory for this figure.")
WAT_OUT_DIR = Path(os.environ["OSFIRO_RUNS"])

CSV_Dict = {"No FIRO": "NOFIRO/POR_1935-2019/NOFIRO-POR_1935-2019.csv.gz",
            "A (Flat Winter Pool)": "OSFIRO_A/POR_1935-2019/OSFIRO_A-POR_1935-2019.csv.gz",
            "C (Start Refill Early)": "OSFIRO_C/POR_1935-2019/OSFIRO_C-POR_1935-2019.csv.gz",
            "E (Hit Full Early)": "OSFIRO_E/POR_1935-2019/OSFIRO_E-POR_1935-2019.csv.gz",
            "K (Early Refill Curve)": "OSFIRO_K/POR_1935-2019/OSFIRO_K-POR_1935-2019.csv.gz",
            }

colorDict = {"Meet Full Demand": "tab:blue",
            "With Cuts": "tab:orange",
#            "With FIRO": "FIRO_Test.gz",
            "Observed": "tab:green"
            }

resvsToPlot = ["Green Peter"]

RULECURVE_CSV_FILE = SHARED_DATA / "common_data/Willamette_Rule_Curves.csv"

startDate =datetime.datetime(2000,10,1)
endDate = datetime.datetime(2001,9,30)


def addCurrentFigureToPPT(prs, fig):
    #Push figure to a new slide in the powerpoint
    # Save to memory buffer
    image_stream = io.BytesIO()
    fig.savefig(image_stream, format="png", bbox_inches="tight")
    image_stream.seek(0)

    # Add slide and insert image
    # Use layout 6 (Blank slide) or 5 (Title only)
    blank_layout = prs.slide_layouts[6]
    slide = prs.slides.add_slide(blank_layout)
    
    slide.shapes.add_picture(
        image_stream,
        left=0,
        top=0,
        width=prs.slide_width,
        height=prs.slide_height
    )
        

def plotStorFreq():
    

    # Initialize presentation
    prs = Presentation()
    # Configure 16:9 Widescreen dimensions
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    fig, ax = plt.subplots(figsize=[9,5])
    altName = "No FIRO"
    dfMay31 = dfMay31Dict[altName]
    df = dfMay31.sort_values("Percentile")
    ax.plot(df["Percentile"], df["Green Peter"], color="black", label="No FIRO", marker=".", zorder=2)
    ax.legend(loc="lower right")
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=1, decimals=0))
    ax.set_xlim([0,1])
    ax.set_ylim([0,255])
    ax.set_xlabel("Percentile of Year (1935-2019)")
    ax.set_ylabel("Storage above minimum conservation (kaf)")
    ax.set_title("Green Peter, May 31 Storage")
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    addCurrentFigureToPPT(prs, fig)    

    #2. zoomed in
    ax.set_xlim([0,0.3]) 
    
    #2.5 with labels
    for idx, row in df.iloc[0:7].iterrows():
        ax.text(row["Percentile"], row["Green Peter"], f" {int(row['Year'])}", ha='left', va='center')
    addCurrentFigureToPPT(prs, fig)          
    
    #3. with max band
    FIRO_SPACE_KAF = 37.2 #max firo space for these alternatives
    ax.fill_between(df["Percentile"], df["Green Peter"], df["Green Peter"] + FIRO_SPACE_KAF, zorder = 1, color="gray", alpha=0.3, label="Max Modeled FIRO Space")
    ax.legend(loc="lower right") 
    addCurrentFigureToPPT(prs, fig)  
    
    #Now add in the alternatives
    altName = "A (Flat Winter Pool)"
    df = dfMay31Dict[altName]
    ax.scatter(df["Percentile"], df["Green Peter"], marker="o", label=altName, zorder=3)
    ax.legend(loc="lower right")
    addCurrentFigureToPPT(prs, fig) 
    
    altName = "C (Start Refill Early)"
    df = dfMay31Dict[altName]
    ax.scatter(df["Percentile"], df["Green Peter"], marker=".", label=altName, zorder=4)
    ax.legend(loc="lower right")
    addCurrentFigureToPPT(prs, fig) 
  
    altName = "E (Hit Full Early)"
    df = dfMay31Dict[altName]
    ax.scatter(df["Percentile"], df["Green Peter"], marker="x", label=altName, zorder=5)  
    ax.legend(loc="lower right")
    addCurrentFigureToPPT(prs, fig) 
  
    # Save final deck
    prs.save(OUTPUT_DIRECTORY / "Dec2026SteeringCommittee.pptx")

##############################################################################
#Main Code

#Calculate the percent of years where we run into rule curve between 01Sep and Oct 31
#dfRuleCurves = pd.read_csv(RULECURVE_CSV_FILE, parse_dates=["Date"], index_col="Date")

dfResSimDict = {}
dfMay31Dict = {}
for altName, csvName in CSV_Dict.items():
    dfResSim = pd.read_csv(WAT_OUT_DIR / csvName, parse_dates=["Timestamp"])
    #Eliminate leap days
    dfResSim = dfResSim.loc[~((dfResSim["Timestamp"].dt.month==2) & (dfResSim["Timestamp"].dt.day==29))].copy()
    dfResSim["Date2001"] = dfResSim["Timestamp"].apply(getDate2001, startMonth=8)
    dfResSim["WillYr"] = dfResSim["Timestamp"].apply(getWillYr)
    dfResSimDict[altName] = dfResSim
    dfMay31 = dfResSim[(dfResSim["Timestamp"].dt.month == 5) & (dfResSim["Timestamp"].dt.day == 31)].copy()
    dfMay31["Year"] = dfResSim["Timestamp"].dt.year
    #Get storage above min con
    dfMay31["Green Peter"] = elevToStor(dfMay31["Green Peter__Elev"], "Green Peter")
    numEvents = len(dfMay31)
    rank = dfMay31["Green Peter"].values.argsort().argsort() + 1 #continues increasing, no duplicates
    percentiles = rank/(numEvents + 1) 
    dfMay31["Percentile"] = percentiles
    #dfMay31["Percentile"] = dfMay31["Green Peter"].rank(pct=True)
    dfMay31Dict[altName] = dfMay31[["Year", "Green Peter", "Percentile"]].copy()


plt.close('all')

plotStorFreq()

