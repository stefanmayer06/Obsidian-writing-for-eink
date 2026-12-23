*** Settings ***
Documentation       Ink pages as files: they come back after the plugin is reloaded and after Obsidian restarts,
...                 open as Markdown, embed in notes; ink pages made with Excalidraw are converted.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With A Two Page Notebook
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    files


*** Test Cases ***
After Reloading The Plugin The Ink Page Is Shown Again With All Strokes
    Reload Ink Notebook
    ${page}=    Get Restored Ink Page    ${INK}
    Should Be True    ${page}[back]
    Should Be Equal As Integers    ${page}[strokes]    3

After Restarting Obsidian The Ink Page Is Shown Again With All Strokes
    Restart Obsidian
    ${page}=    Get Restored Ink Page    ${INK}
    Should Be True    ${page}[back]
    Should Be Equal As Integers    ${page}[strokes]    3

Open As Markdown Shows The File In The Editor
    Open File    ${INK}
    Open As Markdown
    ${path}=    Wait For View    markdown
    Should Be Equal    ${path}    ${INK}

Opening An Ink Page As Markdown Elsewhere Shows The Ink View
    Open In View    ${INK}    markdown
    ${path}=    Wait For View    ink-notebook
    Should Be Equal    ${path}    ${INK}

An Embedded Ink Page Shows Its Pages
    ${link}=    Evaluate    $INK.removesuffix('.md')
    Create Vault File    Embed test.md    \# Embed\n\n![[${link}]]\n
    Open In View    Embed test.md    markdown    preview
    ${canvases}=    Count Embedded Page Canvases
    Should Be Equal As Integers    ${canvases}    2

An Ink Page Made With Excalidraw Is Converted With Its Paper, Writing And Text
    Create Excalidraw Ink Page    Old/Attachments/Old page.excalidraw.md    Old/Old page.md    excalidraw/old-page.json
    Sleep    1s    the metadata cache reads them
    Run Command    ink-notebook:migrate-excalidraw
    Click    .modal.ink-confirm button.mod-cta
    Vault File Should Exist    Old/Attachments/Old page.ink.md    timeout=8s
    ${ink}=    Parse Ink File    Old/Attachments/Old page.ink.md
    Length Should Be    ${ink}[pages]    1
    Should Be Equal    ${ink}[pages][0][paper]    dots
    Should Be Equal As Integers    ${ink}[pages][0][strokes]    1
    Should Be Equal    ${ink}[pages][0][texts]    ${{ ["typed"] }}
    Should Be Equal    ${ink}[regions]    ${{ ["region1"] }}    diagram areas keep their ids
    Vault File Should Match    Old/Old page.md    ink-drawing: "\\[\\[Old/Attachments/Old page\\.ink\\]\\]"

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment With A Two Page Notebook
    Open Test Environment
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    Write Words    100    150    120    90
    Add Page    end
    Write Word    100    150
    Wait Until Ink File Has    ${INK}    strokes=3
