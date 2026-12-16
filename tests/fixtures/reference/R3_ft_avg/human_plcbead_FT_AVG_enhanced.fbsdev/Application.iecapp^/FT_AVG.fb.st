FUNCTION_BLOCK FT_AVG

	VAR_INPUT
		IN :	REAL;
		E :	BOOL := TRUE;
		N :	INT := INT#32;
		RST :	BOOL;
	END_VAR

	VAR_OUTPUT
		AVG :	REAL;
	END_VAR

	VAR
		buff :	delay;
		i :	INT;
		init :	BOOL;
	END_VAR


	buff.N := LIMIT(0, N, 32);

	IF NOT init OR rst THEN
		FOR i := 1 TO N DO
			buff(in := in);
		END_FOR;
		avg := in;
		init := TRUE;
	ELSIF E THEN
		buff(in := in);
		avg := avg + (in - buff.out ) / INT_TO_REAL(N);
	END_IF;

END_FUNCTION_BLOCK
