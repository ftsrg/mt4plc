METHOD Test1
VAR_INPUT
END_VAR

CoUnit.TEST('Test1');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 1;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('1', sut.HexString, 'Test1 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
