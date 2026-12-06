METHOD Test5
VAR_INPUT
END_VAR

CoUnit.TEST('Test5');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.x0 := TRUE;
sut.x1 := FALSE;
sut.x2 := TRUE;
sut.x3 := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.y0, 'Test5 failed for y0');
AssertEquals_BOOL(FALSE, sut.y1, 'Test5 failed for y1');

CoUnit.TEST_FINISHED();

END_METHOD
