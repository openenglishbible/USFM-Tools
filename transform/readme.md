# USFM Tools - Transform 

This project comprises a framework for transforming .usfm files into specified targets.

It is primarily used for the Open English Bible, and may need adjustment if used for other purposes.

# Installation

# Prerequisites

    pip3 install pyparsing
    
    Install Typst for PDF output (--target=typst):
    https://typst.app
    
    Optionally, install EPUBCheck to check ePub output (--target=epub):
    https://www.w3.org/publishing/epubcheck/
    
# Get code

    git clone https://github.com/openenglishbible/USFM-Tools.git
    cd USFM-Tools/transform

# Run

    python transform.py --target=singlehtml --usfmDir=/path/to/usfmfiles/ --builtDir=built/ --name=MyTranslation

