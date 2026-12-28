<template>
	<!-- shows nothing -->
</template>
<script setup lang="ts">
// This banner asked customers of a hosting service to pay, which ClickNBalance has no part in. It stays, empty, because the
// screens of add-on apps (Insights, for one) import it and can't be built without it.
import type { TrialBannerProps } from "./types";

defineOptions({ inheritAttrs: false });
defineProps<TrialBannerProps>();
</script>
