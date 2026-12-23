*** Settings ***
Documentation       The settings tab (rendered by Obsidian from Ink Notebook's setting definitions) and the
...                 setup assistant, which opens by itself on the first run.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Test Environment
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           core    settings


*** Test Cases ***
The Settings Tab Shows Every Section
    Open Ink Notebook Settings
    ${names}=    Get Setting Names
    Log    ${names}
    FOR    ${name}    IN
    ...    Setup assistant    Pen side button    Favourite pens    Toolbar    Instant ink
    ...    Where new pages go    Paper for new pages    Daily notes    Azure endpoint    Azure key
    ...    Test connection    E-ink optimisations    Folder for papers from arXiv    Folder for libraries
        List Should Contain Value    ${names}    ${name}
    END
    Take Screenshot    settings

A Setting Changed In The Tab Is Used And Saved
    Open Ink Notebook Settings
    Choose In Setting    Pen side button    lasso
    Wait Until Keyword Succeeds    3s    0.2s    Plugin Setting Should Be    sideButton    lasso
    ${data}=    Get Saved Plugin Data
    Should Be Equal    ${data}[sideButton]    lasso
    [Teardown]    Run Keywords    Set Plugin Settings    sideButton=eraser    AND    Finish Test

Test Connection Reaches Azure
    Configure Azure    fallback=${{ ["Ink"] }}
    Open Ink Notebook Settings
    Click Button In Setting    Test connection    Test
    Wait For Element    .mod-settings .ink-test-status.is-ok    timeout=10s
    ${status}=    Get Text    .mod-settings .ink-test-status
    Should Start With    ${status}    ✓ Connected
    ${stats}=    Get Azure Stats
    Should Be True    ${stats}[requestCount] >= 1

Test Connection Says What Is Wrong
    Configure Azure    mode=401
    Open Ink Notebook Settings
    Click Button In Setting    Test connection    Test
    Wait For Element    .mod-settings .ink-test-status.is-error    timeout=10s
    ${status}=    Get Text    .mod-settings .ink-test-status
    Should Start With    ${status}    ✗
    [Teardown]    Run Keywords    Configure Azure    AND    Finish Test

The Setup Assistant Opens On The First Run And Creates The First Ink Page
    Set Plugin Settings    setupDone=${False}
    Reload Ink Notebook
    Modal Should Be Open    Welcome to Ink Notebook    timeout=5s
    ${steps}=    Get Texts    .modal .ink-step-title
    Length Should Be    ${steps}    3
    Take Screenshot    setup-assistant
    Click    .modal button:text-is("Create my first ink page")
    ${path}=    Wait For View    ink-notebook
    Should Match Regexp    ${path}    ^Ink/Attachments/.+\\.ink\\.md$
    Plugin Setting Should Be    setupDone    ${True}
    ${data}=    Get Saved Plugin Data
    Should Be True    ${data}[setupDone]

The Setup Assistant Can Be Opened Again And Closed
    Run Command    ink-notebook:open-setup
    Modal Should Be Open    Welcome to Ink Notebook
    Click    .modal button:text-is("Close")
    Element Should Not Exist    .modal-container

No Errors In Obsidian
    Console Should Be Clean    Access denied    401


*** Keywords ***
Plugin Setting Should Be
    [Arguments]    ${name}    ${expected}
    ${value}=    Get Plugin Setting    ${name}
    Should Be Equal    ${value}    ${expected}
