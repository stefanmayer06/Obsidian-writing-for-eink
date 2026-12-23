*** Settings ***
Documentation       Every command of the ink page (Ctrl/Cmd+P), and the commands that other suites do not run:
...                 each does what its name says.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With An Ink Page
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    commands


*** Test Cases ***
The Tool Commands Pick Their Tool
    FOR    ${tool}    IN    marker    eraser    lasso    shape    fill    text    pen
        Run Command    ink-notebook:tool-${tool}
        ${tools}=    Get Tool State
        Should Be Equal    ${tools}[tool]    ${tool}
    END
    ${saved}=    Get Plugin Setting    tools
    Should Be Equal    ${saved}[tool]    pen    the tool is remembered

Add A Page After This One, Next And Previous Page
    Run Command    ink-notebook:add-page-after
    Page Should Have    pages=2    index=1
    Run Command    ink-notebook:previous-page
    Page Should Have    index=0
    Run Command    ink-notebook:next-page
    Page Should Have    index=1

Delete This Page Asks First
    Run Command    ink-notebook:delete-page
    Modal Should Be Open    Delete page 2?
    Click    .modal button:text-is("Delete page")
    Page Should Have    pages=1

Undo And Redo On The Ink Page
    Write Word    300    600
    ${n}=    Get Page Info
    Run Command    ink-notebook:undo
    Page Should Have    strokes=${{ $n['strokes'] - 1 }}
    Run Command    ink-notebook:redo
    Page Should Have    strokes=${n}[strokes]

Change The Paper Opens The Paper Dialog
    Run Command    ink-notebook:change-paper
    Wait For Element    .modal.ink-paper-picker

Add A Page With Paper And Position Opens The Paper Dialog
    Run Command    ink-notebook:add-paper-page
    Wait For Element    .modal.ink-paper-picker
    Click    .modal.ink-paper-picker button.mod-cta
    Page Should Have    pages=2

The Object Library Command Opens The Library
    Run Command    ink-notebook:object-library
    Wait For Element    .workspace-leaf.mod-active .ink-library-panel
    [Teardown]    Run Keywords    Run Keyword And Ignore Error    Click In Active Leaf    .ink-library-close    AND    Finish Test

Export This Page As An Image
    [Documentation]    The picture is saved next to the text page and shown.
    Run Command    ink-notebook:export-page-image
    Notice Should Appear    Saved    timeout=10s
    ${images}=    Get Vault Files    – page \\d+\\.png$
    Length Should Be    ${images}    1
    ${shown}=    Wait For View    image
    Should Be Equal    ${shown}    ${images}[0]
    [Teardown]    Run Keywords    Open File    ${INK}    AND    Finish Test

Export Annotated PDF Needs PDF Pages
    Run Command    ink-notebook:export-annotated-pdf
    Notice Should Appear    This ink page has no PDF pages

Transcribe Now Updates The Text Page
    ${responses}=    Evaluate    [["Transcribed now"]]
    Configure Azure    responses=${responses}
    Run Command    ink-notebook:transcribe-now
    Vault File Should Contain    ${TEXT}    Transcribed now    timeout=10s

Re-transcribe From Scratch Throws Away Edits In The Transcript
    [Documentation]    It rebuilds the transcript from what was recognised (Azure is not asked again).
    ${md}=    Read Vault File    ${TEXT}
    ${edited}=    Replace String    ${md}    Transcribed now    Edited by hand
    Create Vault File    ${TEXT}    ${edited}
    Configure Azure
    Run Command    ink-notebook:retranscribe
    ${md}=    Vault File Should Contain    ${TEXT}    Transcribed now    timeout=10s
    Should Not Contain    ${md}    Edited by hand
    Azure Request Count Should Be    0

Side By Side Shows The Ink And The Text Page
    Run Command    ink-notebook:side-by-side
    Wait Until JavaScript Is True
    ...    (() => { const shown = []; app.workspace.iterateRootLeaves((l) => { shown.push(l.view.getViewType() + ' ' + l.view.file?.path); }); return shown.includes('ink-notebook ${INK}') && shown.includes('markdown ${TEXT}'); })()
    ...    5s
    [Teardown]    Run Keywords    Close All Tabs    AND    Open File    ${INK}    AND    Finish Test

Flip Between Ink And Text Page
    Run Command    ink-notebook:flip-page
    ${path}=    Wait For View    markdown
    Should Be Equal    ${path}    ${TEXT}
    Run Command    ink-notebook:flip-page
    ${path}=    Wait For View    ink-notebook
    Should Be Equal    ${path}    ${INK}

Toggle E-ink Optimisations
    Run Command    ink-notebook:toggle-eink
    Notice Should Appear    E-ink optimisations on.
    JavaScript Should Be True    document.body.classList.contains('ink-eink')
    Run Command    ink-notebook:toggle-eink
    Notice Should Appear    E-ink optimisations off.
    JavaScript Should Be True    !document.body.classList.contains('ink-eink')

Annotate An Image
    Create Test Image    Pictures/Whiteboard.png
    Sleep    0.5s
    Run Command    ink-notebook:annotate-image
    Fill Input    .prompt-input    Whiteboard.png
    Press Keys    Enter
    ${path}=    Wait For View    ink-notebook    matching=Whiteboard \\(annotated\\)\\.ink\\.md$
    ${info}=    Get Page Info
    Should Be Equal    ${info}[paper]    image
    Write Word    100    150
    Page Should Have    strokes=1

No Errors In Obsidian
    Console Should Be Clean


*** Keywords ***
Open Environment With An Ink Page
    Open Test Environment
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    ${text}=    Text Page Of    ${path}
    VAR    ${TEXT}    ${text}    scope=SUITE
    Write Word    100    150
