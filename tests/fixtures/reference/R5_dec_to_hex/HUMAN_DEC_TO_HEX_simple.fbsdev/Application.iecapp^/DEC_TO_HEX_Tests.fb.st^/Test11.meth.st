METHOD Test11
VAR_INPUT
END_VAR

CoUnit.TEST('Test11');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 1048575;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('FFFFF', sut.HexString, 'Test11 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
