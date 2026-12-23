*** Settings ***
Documentation       Imported by every suite: the keyword libraries, the environment's set-up and tear-down,
...                 and readable keywords built from them.
Library             TestEnv
Library             Obsidian
Library             Ink
Library             Services
Library             Bridge
Library             Collections
Library             String
Library             OperatingSystem


*** Variables ***
${PROFILE}          desktop
${REUSE}            False


*** Keywords ***
Open Test Environment
    [Documentation]    Suite Setup: a fresh environment playing ``profile`` (default: ``${PROFILE}``).
    [Arguments]    ${profile}=${PROFILE}
    IF    $profile == 'boox'
        ${bridge}=    Bridge Is Available
        Skip If    not ${bridge}    the Bridge's host is not set up: run robot/bin/setup without --no-bridge
    END
    ${info}=    Start Environment    ${profile}
    Configure Azure
    RETURN    ${info}

Close Test Environment
    [Documentation]    Suite Teardown.
    Run Keyword And Ignore Error    Close Modals
    Stop Environment

Finish Test
    [Documentation]    Test Teardown: on failure the log gets a screenshot, page errors and changed files;
    ...    then dialogs are closed and notices removed.
    Run Keyword If Test Failed    Capture Failure Artifacts
    Run Keyword And Ignore Error    Close Modals
    Run Keyword And Ignore Error    Remove Notices

Open Ink Page
    [Documentation]    A new ink page with the pen selected; returns its .ink.md path.
    [Arguments]    ${name}=${None}
    ${path}=    Create Ink Page    ${name}
    Select Tool    pen
    RETURN    ${path}

Text Page Of
    [Documentation]    The text page that goes with an ink page (Ink/Attachments/X.ink.md → Ink/X.md).
    [Arguments]    ${ink path}
    ${text}=    Replace String Using Regexp    ${ink path}    ^(.*)/Attachments/(.*)\\.ink\\.md$    \\1/\\2.md
    RETURN    ${text}

Flip To Text Page
    [Documentation]    The toolbar's text page button: the handwriting is transcribed and the text page opens.
    Click Toolbar    .ink-tb-text
    ${path}=    Wait For View    markdown
    RETURN    ${path}

Flip To Ink Page
    [Documentation]    Back from the text page to its ink page (the view's ink page action).
    Run Command    ink-notebook:flip-page
    ${path}=    Wait For View    ink-notebook
    RETURN    ${path}

Write Words
    [Documentation]    Handwritten words in a row at ``y``: one per width given.
    [Arguments]    ${x}    ${y}    @{widths}
    VAR    ${at}    ${x}
    FOR    ${w}    IN    @{widths}
        Write Word    ${at}    ${y}    ${w}    30
        ${at}=    Evaluate    ${at} + ${w} + 15
    END

Erase Across
    [Documentation]    Rub the eraser along a line (the eraser tool, then back to the pen).
    [Arguments]    ${x1}    ${y1}    ${x2}    ${y2}
    Select Tool    eraser
    Draw Line    ${x1}    ${y1}    ${x2}    ${y2}
    Select Tool    pen

Select With Lasso
    [Documentation]    Draw a lasso loop around a rectangle of the page.
    [Arguments]    ${x}    ${y}    ${w}    ${h}
    Select Tool    lasso
    ${loop}=    Get Box Points    ${x}    ${y}    ${w}    ${h}
    Draw Stroke    ${loop}
