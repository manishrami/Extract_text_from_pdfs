"""
PDF Text Extraction Script with Multiple Fallback Methods
===========================================================
Purpose: Extract text from PDF files with robust error handling and progress tracking.
Author: Improved version for SLP research
"""

import csv
import argparse  # WHY: Allows flexible command-line usage instead of hardcoding paths
from pathlib import Path
from typing import Tuple, Optional  # WHY: Type hints make code more maintainable and catch errors

from pdfminer.high_level import extract_text as pdfminer_extract
from PyPDF2 import PdfReader


def extract_with_pdfminer(path: Path) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract text using PDFMiner.six library.
    
    WHY use PDFMiner first:
    - Better at handling complex PDFs with embedded fonts
    - More accurate with academic papers and research articles
    - Preserves text layout better than PyPDF2
    
    Returns: (text, error_message) - one will be None
    """
    try:
        text = pdfminer_extract(path)
        
        # WHY check for empty text: Some PDFs open successfully but contain no extractable text
        # (e.g., image-only scans without OCR). We want to try the next method instead.
        if text and len(text.strip()) > 0:
            return text, None
        return None, "pdfminer returned empty text"
        
    except Exception as e:
        # WHY catch broad Exception: PDF corruption can cause many different error types.
        # We want to try the next extraction method rather than crashing.
        return None, f"pdfminer error: {e}"


def extract_with_pypdf(path: Path) -> Tuple[Optional[str], Optional[str]]:
    """
    Extract text using PyPDF2 library.
    
    WHY use PyPDF2 as fallback:
    - Faster than PDFMiner for simple PDFs
    - Sometimes succeeds when PDFMiner fails due to different parsing approach
    - Good for standard PDFs without complex formatting
    
    Returns: (text, error_message) - one will be None
    """
    try:
        reader = PdfReader(path)
        text = ""
        
        # WHY iterate pages: PyPDF2 requires page-by-page extraction
        for page in reader.pages:
            # WHY use 'or ""': extract_text() can return None, and we need a string for concatenation
            text += page.extract_text() or ""
            
        if text and len(text.strip()) > 0:
            return text, None
        return None, "PyPDF2 returned empty text"
        
    except Exception as e:
        return None, f"PyPDF2 error: {e}"


def extract_pdf(path: Path) -> Tuple[Optional[str], str]:
    """
    Try multiple extraction methods in order of reliability.
    
    WHY use multiple methods:
    - No single PDF library works for all PDFs
    - Research articles vary widely in format and quality
    - Fallback approach maximizes successful extractions
    
    Returns: (text, method_name_or_error)
    """
    # WHY try PDFMiner first: It's more accurate for academic papers, which is likely your use case
    text, err = extract_with_pdfminer(path)
    if text:
        return text, "pdfminer"
    
    # WHY try PyPDF2 second: It uses different parsing, so may succeed where PDFMiner failed
    text, err2 = extract_with_pypdf(path)
    if text:
        return text, "pypdf"
    
    # WHY return combined errors: Helps diagnose which method came closest to working
    return None, f"Both methods failed: {err} | {err2}"


def validate_text_quality(text: str, min_words: int = 100) -> Tuple[bool, str]:
    """
    Check if extracted text meets minimum quality standards.
    
    WHY validate quality:
    - Some PDFs extract as gibberish (encoding issues)
    - Image-only PDFs may extract a few stray characters
    - Alerts you to PDFs that need manual review or OCR
    
    Args:
        text: Extracted text to validate
        min_words: Minimum word count to consider valid (default 100)
        
    Returns: (is_valid, warning_message)
    """
    words = text.split()
    word_count = len(words)
    
    if word_count < min_words:
        return False, f"Text too short: only {word_count} words (expected {min_words}+)"
    
    # WHY check for gibberish: Calculate ratio of alphabetic characters
    # Academic text should be mostly readable characters, not symbols
    alpha_chars = sum(c.isalpha() for c in text)
    total_chars = len(text.replace(" ", "").replace("\n", ""))
    
    if total_chars > 0:
        alpha_ratio = alpha_chars / total_chars
        # WHY use 0.5 threshold: Even with equations/tables, academic text should be >50% letters
        if alpha_ratio < 0.5:
            return False, f"Possible gibberish: only {alpha_ratio:.1%} alphabetic characters"
    
    return True, ""


def process_pdf_folder(
    pdf_folder: str = "PDFs",
    output_csv: str = "extracted_texts.csv",
    force_reprocess: bool = False,
    min_words: int = 100
) -> None:
    """
    Process all PDFs in a folder and extract their text.
    
    WHY separate function from main: Makes the code reusable as a module, not just a script
    
    Args:
        pdf_folder: Path to folder containing PDFs
        output_csv: Path for summary CSV file
        force_reprocess: If True, reprocess all files even if already extracted
        min_words: Minimum word count for quality validation
    """
    pdf_folder_path = Path(pdf_folder)
    
    # WHY check folder exists: Fail fast with clear error instead of silent failure later
    if not pdf_folder_path.exists():
        raise FileNotFoundError(
            f"PDF folder not found: '{pdf_folder_path}'\n"
            f"Current directory: {Path.cwd()}\n"
            f"Please create the folder or specify a different path."
        )
    
    # WHY check if it's actually a directory: User might pass a file path by mistake
    if not pdf_folder_path.is_dir():
        raise NotADirectoryError(f"'{pdf_folder_path}' is not a directory")
    
    text_dir = Path("extracted_texts")
    text_dir.mkdir(exist_ok=True)
    
    # WHY convert to list first: Allows counting total files for progress indication
    pdf_files = list(pdf_folder_path.glob("*.pdf"))
    
    # WHY check for empty folder: Give helpful feedback instead of silent success
    if not pdf_files:
        print(f"⚠️  No PDF files found in '{pdf_folder_path}'")
        return
    
    print(f"Found {len(pdf_files)} PDF files to process\n")
    
    rows = []
    processed_count = 0
    skipped_count = 0
    failed_count = 0
    
    for i, pdf_path in enumerate(pdf_files, start=1):
        # WHY use .stem instead of .name: Removes .pdf extension to avoid "file.pdf.txt"
        txt_path = text_dir / f"{pdf_path.stem}.txt"
        
        # WHY show progress with fraction: Helps estimate time remaining for large batches
        print(f"[{i}/{len(pdf_files)}] {pdf_path.name}")
        
        # WHY check modification times: Saves hours when rerunning script on large datasets
        # Only reprocess if PDF is newer than extracted text
        if not force_reprocess and txt_path.exists():
            if txt_path.stat().st_mtime >= pdf_path.stat().st_mtime:
                print(f"  ✓ Skipping (already extracted and up-to-date)")
                skipped_count += 1
                rows.append({
                    "filename": pdf_path.name,
                    "method": "cached",
                    "error": None,
                    "word_count": None,
                    "quality_warning": None
                })
                continue
        
        # Attempt extraction
        text, method_or_error = extract_pdf(pdf_path)
        
        if text:
            # WHY validate before saving: Catches problems early while filename is on screen
            is_valid, warning = validate_text_quality(text, min_words)
            word_count = len(text.split())
            
            # WHY always save even if quality warning: You might want the partial text anyway
            with open(txt_path, "w", encoding="utf-8") as f:
                f.write(text)
            
            status_icon = "✓" if is_valid else "⚠️"
            print(f"  {status_icon} Extracted with {method_or_error} ({word_count:,} words)")
            
            if warning:
                print(f"     Warning: {warning}")
            
            processed_count += 1
            rows.append({
                "filename": pdf_path.name,
                "method": method_or_error,
                "error": None,
                "word_count": word_count,
                "quality_warning": warning if warning else None
            })
        else:
            # Extraction failed
            print(f"  ✗ FAILED: {method_or_error}")
            failed_count += 1
            rows.append({
                "filename": pdf_path.name,
                "method": None,
                "error": method_or_error,
                "word_count": None,
                "quality_warning": None
            })
    
    # WHY write CSV summary: Provides audit trail and helps identify problematic PDFs
    # CSV is better than plain text because you can analyze it in Excel/R/Python
    with open(output_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "filename", "method", "error", "word_count", "quality_warning"
        ])
        writer.writeheader()
        writer.writerows(rows)
    
    # WHY print summary statistics: Gives you quick overview without opening CSV
    print("\n" + "="*60)
    print("EXTRACTION SUMMARY")
    print("="*60)
    print(f"Total PDFs found:       {len(pdf_files)}")
    print(f"Successfully extracted: {processed_count}")
    print(f"Skipped (cached):       {skipped_count}")
    print(f"Failed:                 {failed_count}")
    print(f"\nResults saved to: {output_csv}")
    print(f"Text files saved to: {text_dir}/")
    
    # WHY warn about failures: Prompts user to check CSV for specific error messages
    if failed_count > 0:
        print(f"\n⚠️  {failed_count} PDFs failed to extract. Check '{output_csv}' for details.")


def main():
    """
    Command-line interface for PDF extraction.
    
    WHY use argparse: Allows script to be flexible without editing code.
    You can call it different ways:
    - python extract_pdfs_improved.py (uses defaults)
    - python extract_pdfs_improved.py --pdf-folder "Research_Articles"
    - python extract_pdfs_improved.py --force-reprocess (redo everything)
    """
    parser = argparse.ArgumentParser(
        description="Extract text from PDF files with multiple fallback methods",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                    # Use default folder "PDFs"
  %(prog)s --pdf-folder "Articles"            # Process different folder
  %(prog)s --force-reprocess                  # Reprocess all PDFs
  %(prog)s --min-words 50                     # Lower quality threshold
  %(prog)s --pdf-folder "Data" --output summary.csv  # Custom paths
        """
    )
    
    parser.add_argument(
        "--pdf-folder",
        default="PDFs",
        help="Folder containing PDF files (default: PDFs)"
    )
    
    parser.add_argument(
        "--output",
        default="extracted_texts.csv",
        help="Output CSV file for summary (default: extracted_texts.csv)"
    )
    
    parser.add_argument(
        "--force-reprocess",
        action="store_true",
        help="Reprocess all PDFs, even if already extracted"
    )
    
    parser.add_argument(
        "--min-words",
        type=int,
        default=100,
        help="Minimum word count for quality validation (default: 100)"
    )
    
    args = parser.parse_args()
    
    # WHY use try-except here: Catches folder-not-found and other errors,
    # displays them nicely instead of ugly Python traceback
    try:
        process_pdf_folder(
            pdf_folder=args.pdf_folder,
            output_csv=args.output,
            force_reprocess=args.force_reprocess,
            min_words=args.min_words
        )
    except (FileNotFoundError, NotADirectoryError) as e:
        print(f"\n❌ Error: {e}")
        return 1
    except KeyboardInterrupt:
        print("\n\n⚠️  Interrupted by user. Partial results may be saved.")
        return 1
    
    return 0


if __name__ == "__main__":
    # WHY call sys.exit: Returns proper exit code to operating system
    # (useful if calling this script from other scripts)
    import sys
    sys.exit(main())
