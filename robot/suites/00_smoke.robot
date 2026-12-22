*** Settings ***
Documentation       The environment works and Ink Notebook starts cleanly from this build.
Resource            ../resources/common.resource
Suite Setup         Open Test Environment
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           smoke    core


*** Test Cases ***
Obsidian Runs With Ink Notebook From This Build
    ${info}=    Get Environment Info
    ${manifest}=    Get File    ${REPO}/manifest.json
    ${manifest}=    Evaluate    json.loads($manifest)
    Should Be Equal    ${info}[plugin]    ${manifest}[version]
    Javascript Should Be True    !!app.viewRegistry.viewByType['ink-notebook']    the ink view is registered
    Javascript Should Be True    !app.plugins.plugins['obsidian-excalidraw-plugin']    no Excalidraw is needed
    ${main}=    Get File    ${REPO}/main.js
    Should Contain    ${main}    ink-notebook-build:${info}[build]    the vault runs the plugin built from this tree

Every Command Is Registered
    [Documentation]    Exactly these: a new command fails here until it is added (and tested, see 35_commands).
    ${commands}=    Get Commands    ink-notebook:
    ${expected}=    Create List
    ...    add-ink-to-note    add-mermaid    add-page-after    add-paper-page    annotate-image    annotate-pdf
    ...    change-paper    delete-page    export-annotated-pdf    export-page-image    export-pdf    flip-page
    ...    import-arxiv    match-up-pages    migrate-excalidraw    new-page    next-page    object-library
    ...    open-setup    open-today-ink    previous-page    process-queue    redo    retranscribe    side-by-side
    ...    toggle-eink    tool-eraser    tool-fill    tool-lasso    tool-marker    tool-pen    tool-shape    tool-text
    ...    transcribe-now    undo
    ${expected}=    Evaluate    sorted('ink-notebook:' + c for c in $expected)
    Lists Should Be Equal    ${commands}    ${expected}

A New Ink Page Opens And Takes A Stroke
    ${path}=    Open Ink Page
    Should Match Regexp    ${path}    ^Ink/Attachments/.+\\.ink\\.md$
    Draw Stroke    100,100    200,150    300,120    400,200
    Page Should Have    strokes=1    pages=1
    Wait Until Ink File Has    ${path}    strokes=1
    Take Screenshot    smoke-first-stroke

The Mock Services Answer
    ${stats}=    Get Azure Stats
    Should Be Equal As Integers    ${stats}[requestCount]    0
    ${requests}=    Get Paper Requests
    Should Be Empty    ${requests}

No Errors In Obsidian
    Console Should Be Clean
