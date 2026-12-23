*** Settings ***
Documentation       Annotating a PDF: its pages become the pages of an ink page (rotated pages keep their
...                 shape), the pen and highlighter write on them, the annotated PDF and the whole notebook
...                 are exported.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With A PDF
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    pdf


*** Variables ***
${ANNOTATED}        Ink/Attachments/Slides (annotated).ink.md


*** Test Cases ***
Annotate A PDF Asks For The PDF And Opens It As An Ink Page
    Run Command    ink-notebook:annotate-pdf
    Fill Input    .prompt-input    Slides.pdf
    Press Keys    Enter
    Wait For View    ink-notebook    ${ANNOTATED}

The Pages Of The PDF Become The Pages Of The Ink Page
    ${pages}=    Get Pdf Pages Of Ink Page    Docs/Slides.pdf
    Length Should Be    ${pages}    3
    FOR    ${i}    ${page}    IN ENUMERATE    @{pages}
        Should Be Equal    ${page}[kind]    pdf
        Should Be Equal As Integers    ${page}[page]    ${i + 1}
    END

A Rotated PDF Page Keeps Its Shape
    ${pages}=    Get Pdf Pages Of Ink Page
    Should Be True    ${pages}[1][h] < ${pages}[1][w]    page 2 is turned by 90°, so it is landscape

The Pen And The Highlighter Write On The PDF
    Sleep    0.8s    the PDF page is drawn
    Write Word    100    300    300    40
    Select Tool    marker
    Draw Line    90    150    600    150
    Select Tool    pen
    Page Should Have    strokes=2
    Take Screenshot    pdf
    Go To Page    2
    Write Word    200    200    200    40
    Page Should Have    strokes=1

Export Annotated PDF Writes A Copy Next To The Text Page
    Run Command    ink-notebook:export-annotated-pdf
    Vault File Should Exist    Ink/Slides (annotated).pdf    timeout=15s
    Sleep    0.5s    written
    ${pdf}=    Get Pdf File Facts    Ink/Slides (annotated).pdf
    Should Be Equal As Integers    ${pdf}[pages]    3
    Should Be Equal As Integers    ${pdf}[rotations][1]    90
    Should Be True    2000 < ${pdf}[bytes] < 200000    the ink is in the PDF as vector paths: ${pdf}[bytes] bytes
    Should Contain    ${pdf}[text][0]    Lecture slide 1    the text of the PDF stays text

Export As PDF Writes The Whole Notebook
    [Documentation]    It is named after the ink page too: the annotated copy goes first.
    Delete Vault File    Ink/Slides (annotated).pdf
    Run Command    ink-notebook:export-pdf
    Vault File Should Exist    Ink/Slides (annotated).pdf    timeout=15s
    Sleep    0.5s    written
    ${pdf}=    Get Pdf File Facts    Ink/Slides (annotated).pdf
    Should Be Equal As Integers    ${pdf}[pages]    3

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment With A PDF
    Open Test Environment
    Create Test Pdf    Docs/Slides.pdf    pages=3    title=Lecture slide    rotate_page=2
    Sleep    1s    Obsidian indexes it
