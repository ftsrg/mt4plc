METHOD Test15
VAR_INPUT
END_VAR

CoUnit.TEST('Test15');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 1073741824;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('40000000', sut.HexString, 'Test15 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
