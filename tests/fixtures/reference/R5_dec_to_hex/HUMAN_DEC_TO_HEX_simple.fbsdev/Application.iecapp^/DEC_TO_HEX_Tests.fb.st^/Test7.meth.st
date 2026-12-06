METHOD Test7
VAR_INPUT
END_VAR

CoUnit.TEST('Test7');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 4095;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('FFF', sut.HexString, 'Test7 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
