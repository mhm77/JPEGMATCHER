# 📸 Multi-threaded JPEG EXIF Matcher

## Project Overview

This is a Python-based utility application designed with **Tkinter** for a graphical user interface (GUI). Its purpose is to match and copy JPEG images from multiple source folders (Cam 1, Cam 2, Cam 3) to a designated output folder, using a reference set of images in a "Final" folder.

The matching is performed by comparing the **EXIF 'DateTimeOriginal'** metadata signature of the reference files against the source files.

## ✨ Key Features

*   **Multi-threading:** Utilizes `concurrent.futures.ThreadPoolExecutor` for fast, simultaneous processing of files. The number of worker threads is **user-configurable**.
*   **Progress Tracking:** Displays a real-time progress bar, file count, and **Estimated Time Remaining (ETR)**.
*   **Custom Duplication Handling:** Includes a **custom modal dialog** to handle existing files in the output folder, with options to **Skip**, **Overwrite**, or **Apply to All** subsequent duplicates.
*   **Final Report:** Generates a summary report detailing successful matches, failed/missing files, and skipped duplicates.
*   **Stop Functionality:** Allows the user to gracefully stop the matching process at any time.

## ⚙️ Requirements

This application requires Python 3.x and the following libraries:

*   **Pillow (PIL):** For reading JPEG EXIF metadata.
*   **Tkinter:** Built into standard Python distributions for the GUI.

You can install the required external library using `pip`:

```bash
pip install Pillow