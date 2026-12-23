*** Settings ***
Documentation       Speed of the pen on a full page and of turning to it; turning Ink Notebook off and on again.
Resource            ../resources/common.resource
Library             InkNotebook
Suite Setup         Open Environment With A Written Page
Suite Teardown      Close Test Environment
Test Teardown       Finish Test
Test Timeout        2 minutes
Test Tags           lifecycle


*** Test Cases ***
A Pen Move Costs Well Under A Millisecond, Also On A Full Page
    [Tags]    perf
    ${total}=    Fill Page With Strokes    300
    Should Be Equal As Integers    ${total}    302
    Start Measuring Pen Moves
    FOR    ${i}    IN RANGE    6
        Write Word    ${{ 100 + $i * 130 }}    840    110    30
    END
    ${t}=    Stop Measuring Pen Moves
    Log    pen move handler on a page with 308 strokes: ${t} ms    console=True
    Should Be True    ${t}[n] > 100    enough moves measured
    Should Be True    ${t}[median] < 0.5    median ${t}[median] ms
    Should Be True    ${t}[p95] < 2    95th percentile ${t}[p95] ms

Turning To A Full Page Is Quick
    [Tags]    perf
    ${ms}=    Measure Turning To Previous Page
    Log    turning to the full page: ${ms} ms    console=True
    Should Be True    ${ms} < 120

Undo Takes It All Back
    [Documentation]    The added page, the 6 words and the 300 strokes.
    FOR    ${i}    IN RANGE    8
        Undo
    END
    ${pages}=    Get Page Numbers
    Should Be Equal As Integers    ${pages}[count]    1
    Page Should Have    strokes=2

Turning Ink Notebook Off Leaves Nothing Behind
    Wait Until Ink File Has    ${INK}    strokes=2
    Evaluate JavaScript    async () => { await app.plugins.disablePluginAndSave('ink-notebook'); return true; }
    JavaScript Should Be True    !app.plugins.plugins['ink-notebook']
    JavaScript Should Be True    !app.viewRegistry.viewByType['ink-notebook']    its view is gone
    JavaScript Should Be True    !document.querySelector('.ink-toolbar')    no toolbar left
    JavaScript Should Be True    !document.body.classList.contains('ink-eink') && !document.body.classList.contains('ink-large-targets')
    ${commands}=    Get Commands    ink-notebook:
    Should Be Empty    ${commands}
    Console Should Be Clean

Turning It On Again Brings The Ink Page Back
    Evaluate JavaScript    async () => { await app.plugins.enablePluginAndSave('ink-notebook'); return true; }
    Wait Until JavaScript Is True    !!app.plugins.plugins['ink-notebook'] && !!app.viewRegistry.viewByType['ink-notebook']    15s
    Open File    ${INK}
    Page Should Have    strokes=2
    Console Should Be Clean


*** Keywords ***
Open Environment With A Written Page
    Open Test Environment
    ${path}=    Open Ink Page
    VAR    ${INK}    ${path}    scope=SUITE
    Write Words    100    150    120    90
